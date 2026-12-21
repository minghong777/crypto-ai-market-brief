from dataclasses import replace
from unittest.mock import Mock
import requests
import pytest
from src.binance_client import BinanceClient, fetch_market_data, parse_custom_symbols, fetch_fear_greed, parse_rss, fetch_news
from src.analytics import analyze_market, funding_crowding_regime
from src.ai_brief import generate_brief, generate_brief_bundle

@pytest.fixture
def demo(): return fetch_market_data(force_demo=True)

@pytest.mark.parametrize('value,code',[(.03,'crowded_longs'),(.04,'crowded_longs'),(-.01,'crowded_shorts'),(-.02,'crowded_shorts'),(0,'neutral'),(.02,'neutral')])
def test_crowding(value,code): assert funding_crowding_regime(value)[0]==code

@pytest.mark.parametrize('raw,expected',[('SUI, tonusdt, arb',['SUIUSDT','TONUSDT','ARBUSDT']),('btc BTCUSDT\nBTC',['BTCUSDT']),('sui, SUI, arb',['SUIUSDT','ARBUSDT'])])
def test_symbols(raw,expected): assert parse_custom_symbols(raw,[])==expected

def test_demo_enriched(demo):
    assert all(q.open_interest_usd and q.long_short_ratio and q.mark_price and q.index_price and q.annualized_funding_pct is not None for q in demo.quotes)
    a=analyze_market(demo); assert a.total_open_interest_usd and a.average_annualized_funding_pct is not None and a.average_long_short_ratio

def test_funding_basis_math(demo):
    q=replace(demo.quotes[0],funding_rate_pct=.01,annualized_funding_pct=10.95,mark_price=101,index_price=100,basis_pct=1)
    assert q.annualized_funding_pct==pytest.approx(q.funding_rate_pct*1095) and q.basis_pct==1

@pytest.mark.parametrize('status',[451,403])
def test_blocked_binance_falls_back_okx(status):
    class R:
        def __init__(self,d,status=200): self.d=d; self.status_code=status
        def raise_for_status(self):
            if self.status_code>=400:
                e=requests.HTTPError('blocked'); e.response=self; raise e
        def json(self): return self.d
    def get(url,params=None,timeout=None,headers=None):
        if 'ticker/24hr' in url: return R({},status)
        if 'market/tickers' in url: return R({'data':[{'instId':'BTC-USDT','last':'10','open24h':'9','high24h':'11','low24h':'8','volCcy24h':'100'}]})
        return R({'data':[]})
    s=BinanceClient(base_urls=('https://binance',),session=Mock(get=get)).fetch(['BTCUSDT'])
    assert s.provider=='OKX' and s.source=='live' and not s.fallback_reason

def test_partial_binance_falls_back():
    class R:
        status_code=200
        def raise_for_status(self): pass
        def json(self): return []
    def get(url,params=None,timeout=None,headers=None):
        if 'ticker/24hr' in url:return R()
        raise requests.ConnectionError('offline')
    s=BinanceClient(base_urls=('https://binance',),session=Mock(get=get)).fetch(['BTCUSDT'])
    assert s.is_demo and s.provider=='Offline Snapshot'

def test_both_fail_offline(demo):
    s=BinanceClient(base_urls=('https://binance',),session=Mock(get=Mock(side_effect=requests.ConnectionError()))).fetch(['BTCUSDT'])
    assert s.is_demo

def test_fng_parse_delta():
    class R:
        def raise_for_status(self): pass
        def json(self): return {'data':[{'value':'14','value_classification':'Fear','timestamp':'1'},{'value':'10'}]}
    assert fetch_fear_greed(Mock(get=Mock(return_value=R()))).delta==4

def test_fng_failure(): assert fetch_fear_greed(Mock(get=Mock(side_effect=TimeoutError()))) is None

def test_rss_parse():
    x='<rss><channel><item><title>Headline</title><link>https://a</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item></channel></rss>'
    assert parse_rss(x,'Feed')[0].title=='Headline'

def test_rss_dedupe_and_timeout():
    x='<rss><channel><item><title>Headline</title><link>https://a</link><pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item></channel></rss>'
    class R:
        text=x
        def raise_for_status(self): pass
    assert len(fetch_news(Mock(get=Mock(return_value=R()))))==1
    assert fetch_news(Mock(get=Mock(side_effect=requests.Timeout())))==()

def test_breadth_filters(demo):
    qs=tuple(replace(q,price_change_pct=v) for q,v in zip(demo.quotes,[3,-4,0,2,-1,1,5,-2]))
    a=analyze_market(replace(demo,quotes=qs))
    assert all(q.price_change_pct>0 for q in a.top_gainers) and all(q.price_change_pct<0 for q in a.top_losers)
    assert abs(a.top_movers[0].price_change_pct)==5

@pytest.mark.parametrize('lang',["en","zh"])
def test_all_red(lang,demo):
    s=replace(demo,quotes=tuple(replace(q,price_change_pct=-abs(q.price_change_pct)-.1) for q in demo.quotes)); out=generate_brief(s,lang)
    assert ('No gainers' in out) if lang=='en' else ('沒有上漲幣種' in out)

@pytest.mark.parametrize('lang',["en","zh"])
def test_all_green(lang,demo):
    s=replace(demo,quotes=tuple(replace(q,price_change_pct=abs(q.price_change_pct)+.1) for q in demo.quotes)); out=generate_brief(s,lang)
    assert ('No decliners' in out) if lang=='en' else ('沒有下跌幣種' in out)

@pytest.mark.parametrize('lang',["en","zh"])
def test_bd_bundle(lang,demo):
    b=generate_brief_bundle(demo,lang); assert b.full_brief and b.vip_message and b.koc_post

@pytest.mark.parametrize('lang',["en","zh"])
def test_cli(lang):
    import subprocess,sys
    p=subprocess.run([sys.executable,'cli.py','--demo','--lang',lang],capture_output=True,text=True)
    assert p.returncode==0 and p.stdout.strip()

@pytest.mark.parametrize('v',[-2,-.01,0,.01,.03,1])
def test_regime_has_label(v): assert len(funding_crowding_regime(v))==2
