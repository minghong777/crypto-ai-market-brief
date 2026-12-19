from __future__ import annotations
import subprocess, sys
from pathlib import Path
from unittest.mock import Mock
from dataclasses import replace
import requests
import pytest
from src.binance_client import BinanceClient, fetch_market_data
from src.analytics import analyze_market
from src.ai_brief import generate_brief, HEADINGS

ROOT = Path(__file__).resolve().parents[1]
def demo(): return fetch_market_data(force_demo=True)
class Response:
    def __init__(self, data=None, status=200): self.data, self.status_code = data, status
    def raise_for_status(self):
        if self.status_code >= 400:
            e=requests.HTTPError(f"HTTP {self.status_code}"); e.response=self; raise e
    def json(self): return self.data

def test_demo_and_breadth_top_movers_mixed():
    s=demo(); a=analyze_market(s)
    assert s.is_demo and len(s.quotes)==8 and a.gainers+a.losers+a.unchanged==8 and a.total_quote_volume>0
    qs=(replace(s.quotes[0],price_change_pct=2),replace(s.quotes[1],price_change_pct=-3),replace(s.quotes[2],price_change_pct=0))
    m=analyze_market(replace(s,quotes=qs))
    assert (m.gainers,m.losers,m.unchanged)==(1,1,1)
    assert m.top_gainers[0].symbol==qs[0].symbol and m.top_losers[0].symbol==qs[1].symbol

def test_spot_base_url_fallback_and_retry(monkeypatch):
    from src.sample_data import SNAPSHOT
    calls=[]; sleeps=[]
    def get(url,params=None,timeout=None):
        calls.append(url)
        if 'first' in url: raise requests.ConnectionError('offline')
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:raise requests.HTTPError('blocked',response=Response(status=451))
        if 'klines' in url:return Response([])
    monkeypatch.setattr('src.binance_client.time.sleep',lambda n:sleeps.append(n))
    result=BinanceClient(base_urls=('https://first','https://second'),attempts=2,backoff=.1,session=Mock(get=get)).fetch(('BTCUSDT',))
    assert not result.is_demo and calls.count('https://first/api/v3/ticker/24hr')==2
    assert 'https://second/api/v3/ticker/24hr' in calls and sleeps[:2]==[.1,.1]

def test_recovered_primary_spot_failure_is_not_reported_as_missing_data():
    from src.sample_data import SNAPSHOT
    def get(url,params=None,timeout=None):
        if 'data-api.binance.vision' in url:
            raise requests.HTTPError('restricted',response=Response(status=451))
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:return Response([])
        if 'klines' in url:return Response(SNAPSHOT['klines_1h'].get(params['symbol'], []))
    result=BinanceClient(attempts=1,session=Mock(get=get)).fetch(('BTCUSDT',))
    assert not result.is_demo
    assert result.fallback_reason is None

def test_all_spot_failures_demo_fallback(monkeypatch):
    monkeypatch.setattr('src.binance_client.time.sleep',lambda _:None)
    r=BinanceClient(base_urls=('https://one','https://two'),attempts=1,session=Mock(get=Mock(side_effect=requests.ConnectionError('offline')))).fetch(('BTCUSDT',))
    assert r.is_demo and r.fallback_reason

@pytest.mark.parametrize('status',[403,418,429,451])
def test_bulk_futures_block_does_not_fan_out(status):
    from src.sample_data import SNAPSHOT
    calls=[]
    def get(url,params=None,timeout=None):
        calls.append((url,params))
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:raise requests.HTTPError('blocked',response=Response(status=status))
        if 'klines' in url:return Response([])
    BinanceClient(base_urls=('https://spot',),attempts=1,session=Mock(get=get)).fetch(('BTCUSDT','ETHUSDT'))
    assert len([c for c in calls if 'premiumIndex' in c[0]])==1

def test_bulk_futures_other_error_falls_back_per_symbol():
    from src.sample_data import SNAPSHOT
    calls=[]
    def get(url,params=None,timeout=None):
        calls.append((url,params))
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:
            if params is None: raise requests.HTTPError('server',response=Response(status=500))
            return Response({'symbol':params['symbol'],'lastFundingRate':'0.0001','markPrice':'1','indexPrice':'1'})
        return Response([])
    q=BinanceClient(base_urls=('https://spot',),attempts=1,session=Mock(get=get)).fetch(('BTCUSDT','ETHUSDT'))
    assert [c[1] for c in calls if 'premiumIndex' in c[0]]==[None,{'symbol':'BTCUSDT'},{'symbol':'ETHUSDT'}]
    assert all(x.funding_rate_pct==.01 for x in q.quotes)

def test_per_symbol_fallback_stops_on_418():
    from src.sample_data import SNAPSHOT
    calls=[]
    def get(url,params=None,timeout=None):
        calls.append(params)
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:raise requests.HTTPError('blocked',response=Response(status=418))
        return Response([])
    BinanceClient(base_urls=('https://spot',),attempts=1,session=Mock(get=get)).fetch(('BTCUSDT','ETHUSDT','SOLUSDT'))
    assert len([x for x in calls if x is None])==1

def test_kline_fallback_across_bases_and_all_fail():
    from src.sample_data import SNAPSHOT
    calls=[]
    def get(url,params=None,timeout=None):
        calls.append(url)
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:return Response([])
        if 'first' in url and 'klines' in url:raise requests.ConnectionError('offline')
        if 'second' in url and 'klines' in url:return Response(SNAPSHOT['klines_1h']['BTCUSDT'])
    s=BinanceClient(base_urls=('https://first','https://second'),attempts=1,session=Mock(get=get)).fetch(('BTCUSDT',))
    assert len(s.quotes[0].candles_1h)>0 and any('second/api/v3/klines' in c for c in calls)
    def fail(url,params=None,timeout=None):
        if 'ticker/24hr' in url:return Response(SNAPSHOT['spot'])
        if 'premiumIndex' in url:return Response([])
        raise requests.ConnectionError('down')
    s=BinanceClient(base_urls=('https://only',),attempts=1,session=Mock(get=fail)).fetch(('BTCUSDT',))
    assert not s.is_demo and s.quotes and not s.quotes[0].candles_1h

def test_alert_types_independently_and_below_boundary():
    q=demo().quotes[0]
    cases=[('large_move',replace(q,price_change_pct=5.0)),('extreme_funding',replace(q,price_change_pct=0,funding_rate_pct=.03)),('high_volatility',replace(q,price_change_pct=0,funding_rate_pct=0,high=q.low*1.08))]
    for expected,quote in cases:
        alerts=analyze_market(replace(demo(),quotes=(quote,))).alerts
        assert [x.type for x in alerts]==[expected]
    for quote in (replace(q,price_change_pct=4.99,funding_rate_pct=0,high=q.low*1.01),replace(q,price_change_pct=0,funding_rate_pct=.029,high=q.low*1.01),replace(q,price_change_pct=0,funding_rate_pct=0,high=q.low*1.079)):
        assert not analyze_market(replace(demo(),quotes=(quote,))).alerts

def test_custom_thresholds_and_brief_propagation():
    s=demo(); default=generate_brief(s,'en'); custom=generate_brief(s,'en',move_threshold=9,funding_threshold=1,volatility_threshold=30)
    assert '**ETHUSDT · Large 24h Move**' in default
    assert '**ETHUSDT · Large 24h Move**' not in custom
    assert 'Large 24h Move' in default

def test_brief_languages_metadata_alert_labels_and_data_grounded_bd():
    for lang in ('zh','en'):
        out=generate_brief(demo(),lang)
        for heading in HEADINGS[lang]: assert f'## {heading}' in out
        assert '2026-12-19 13:42 (台北時間 / Taipei)' in out
        assert 'ETHUSDT' in out and '8' in out
    zh=generate_brief(demo(),'zh')
    assert '**資料時間：**' in zh and '**資料來源：**' in zh
    assert '24 小時大幅波動' in zh and '台北時間' in zh
    assert '大幅波動' in zh and '資金費率為正' in zh

def test_preview_labels_and_zero_breadth_mover_wording():
    s=demo()
    en=generate_brief(s,'en')
    zh=generate_brief(s,'zh')
    assert '> Preview mode: built-in structured brief — add an OpenAI-compatible API key for live LLM synthesis.' in en
    assert '> 預覽模式：內建結構化摘要；加入 OpenAI 相容 API 金鑰即可使用即時 LLM 綜整。' in zh

    all_up=replace(s,quotes=tuple(replace(q,price_change_pct=abs(q.price_change_pct)+0.1) for q in s.quotes))
    en_up=generate_brief(all_up,'en')
    zh_up=generate_brief(all_up,'zh')
    assert 'Lowest performers (all still positive):' in en_up and 'Largest decliners:' not in en_up
    assert '相對較弱（仍為上漲）：' in zh_up and '跌幅較大：' not in zh_up

    all_down=replace(s,quotes=tuple(replace(q,price_change_pct=-abs(q.price_change_pct)-0.1) for q in s.quotes))
    en_down=generate_brief(all_down,'en')
    zh_down=generate_brief(all_down,'zh')
    assert 'Top 24h performers (all non-positive):' in en_down and 'Top 24h gainers:' not in en_down
    assert '相對較佳（皆未上漲）：' in zh_down and '24 小時漲幅領先：' not in zh_down

def test_llm_success_missing_sections_label_secret_safety_and_failure():
    content='\n'.join(f'## {x}\ncontent' for x in HEADINGS['zh'])
    client=Mock(); client.chat.completions.create.return_value=Mock(choices=[Mock(message=Mock(content=content))])
    result=generate_brief(demo(),'zh',api_key='private-key',client=client)
    assert 'AI 生成摘要（LLM）' in result and all(f'## {h}' in result for h in HEADINGS['zh']) and 'private-key' not in result
    client.chat.completions.create.return_value=Mock(choices=[Mock(message=Mock(content='## 市場總覽\nprivate-key'))])
    fallback=generate_brief(demo(),'zh',api_key='private-key',client=client)
    assert 'LLM 綜整失敗' in fallback and all(f'## {h}' in fallback for h in HEADINGS['zh']) and 'private-key' not in fallback
    client.chat.completions.create.side_effect=RuntimeError('private-key leaked?')
    assert 'private-key' not in generate_brief(demo(),'zh',api_key='private-key',client=client)

@pytest.mark.parametrize('lang',['zh','en'])
def test_cli_demo_and_output(lang,tmp_path):
    target=tmp_path/'brief.md'
    p=subprocess.run([sys.executable,'cli.py','--demo','--lang',lang,'--output',str(target)],cwd=ROOT,text=True,capture_output=True)
    assert p.returncode==0,p.stderr
    for h in HEADINGS[lang]: assert f'## {h}' in p.stdout
    assert target.read_text(encoding='utf-8')==p.stdout

def test_cli_invalid_args():
    p=subprocess.run([sys.executable,'cli.py','--lang','fr'],cwd=ROOT,text=True,capture_output=True)
    assert p.returncode==2 and 'invalid choice' in p.stderr

def test_streamlit_apptest_demo_and_generate(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from src.binance_client import BinanceClient
    monkeypatch.setattr(BinanceClient, 'fetch', lambda self, symbols=(), force_demo=False: self._demo(symbols))
    at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=20).run()
    at.session_state['brief']=''
    # AppTest selects bundled demo without network by forcing the mode toggle.
    at.toggle[0].set_value(True).run()
    assert not at.exception and any('Market snapshot' in h.value for h in at.subheader)
    generate=next(button for button in at.button if button.label=='Generate Daily Brief')
    generate.click().run()
    assert any('Market Overview' in md.value for md in at.markdown if hasattr(md,'value'))
