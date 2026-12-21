"""Multi-provider public market data client with an offline snapshot fallback."""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
import json
import xml.etree.ElementTree as ET
from typing import Any, Mapping, Sequence
import requests
from .sample_data import SNAPSHOT

DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "AVAXUSDT", "LINKUSDT")
DEFAULT_BASE_URLS = ("https://data-api.binance.vision", "https://api.binance.com")
RSS_FEEDS = {"Cointelegraph":"https://cointelegraph.com/rss", "Decrypt":"https://decrypt.co/feed", "CryptoSlate":"https://cryptoslate.com/feed/"}

@dataclass(frozen=True)
class Candle:
    open_time:int; open:float; high:float; low:float; close:float; volume:float

@dataclass(frozen=True)
class FearGreedIndex:
    value:int; label:str; timestamp:str; delta:int|None=None

@dataclass(frozen=True)
class NewsItem:
    title:str; link:str; source:str; published_at:str

@dataclass(frozen=True)
class MarketQuote:
    symbol:str; price:float; price_change_pct:float; quote_volume:float; high:float; low:float
    funding_rate_pct:float|None; mark_price:float|None; index_price:float|None
    candles_1h:tuple[Candle,...]; candles_4h:tuple[Candle,...]
    annualized_funding_pct:float|None=None; basis_pct:float|None=None; open_interest_usd:float|None=None
    long_short_ratio:float|None=None; provider:str="Binance"

@dataclass(frozen=True)
class MarketSnapshot:
    quotes:tuple[MarketQuote,...]; is_demo:bool; source:str; fetched_at:str; fallback_reason:str|None=None
    provider:str="Binance"; fear_greed:FearGreedIndex|None=None; news:tuple[NewsItem,...]=()
    @property
    def notice(self): return self.fallback_reason

def parse_custom_symbols(raw:str, base_symbols:Sequence[str]=DEFAULT_SYMBOLS)->list[str]:
    out=[]
    for item in list(base_symbols)+str(raw or "").replace(","," ").split():
        s=item.strip().upper().replace("/USDT","").replace("-USDT","")
        if not s: continue
        s=s if s.endswith("USDT") else s+"USDT"
        if s not in out: out.append(s)
    return out

def _get(session,url,params=None,timeout=6):
    r=session.get(url,params=params,timeout=timeout,headers={"User-Agent":"CryptoMarketBrief/2.0 (+public market data)"})
    r.raise_for_status(); return r.json()

def fetch_fear_greed(session=None,timeout=6):
    try:
        data=_get(session or requests.Session(),"https://api.alternative.me/fng/",{"limit":2},timeout).get("data",[])
        if not data:return None
        return FearGreedIndex(int(data[0]["value"]),data[0]["value_classification"],str(data[0].get("timestamp","")),int(data[0]["value"])-int(data[1]["value"]) if len(data)>1 else None)
    except Exception:return None

def parse_rss(xml_text,source):
    root=ET.fromstring(xml_text); items=[]
    for el in root.findall(".//item"):
        title=(el.findtext("title") or "").strip(); link=(el.findtext("link") or "").strip(); date=(el.findtext("pubDate") or "").strip()
        if title and link: items.append(NewsItem(title,link,source,date))
    return items

def fetch_news(session=None,timeout=6):
    sess=session or requests.Session()
    def one(source,url):
        try:
            r=sess.get(url,timeout=timeout,headers={"User-Agent":"Mozilla/5.0 CryptoMarketBrief/2.0"}); r.raise_for_status(); return parse_rss(r.text,source)
        except Exception:return []
    with ThreadPoolExecutor(max_workers=3) as pool: groups=list(pool.map(lambda x:one(*x),RSS_FEEDS.items()))
    unique={}
    for item in sum(groups,[]): unique.setdefault(item.title.casefold(),item)
    def stamp(x):
        try:return parsedate_to_datetime(x.published_at).timestamp()
        except Exception:return 0
    return tuple(sorted(unique.values(),key=stamp,reverse=True)[:6])

class BinanceClient:
    def __init__(self,base_urls=DEFAULT_BASE_URLS,timeout=6,attempts=1,backoff=0,session=None):
        self.base_urls=tuple(base_urls); self.timeout=timeout; self.session=session or requests.Session()
    def _get(self,url,params=None):return _get(self.session,url,params,self.timeout)
    @staticmethod
    def _candle(rows):
        rows=list(rows or [])
        # OKX sends newest first; Binance sends oldest first.
        if rows and len(rows[0])==9: rows.reverse()
        return tuple(Candle(int(x[0]),float(x[1]),float(x[2]),float(x[3]),float(x[4]),float(x[5])) for x in rows)
    def _demo(self,symbols,reason=None):
        fm={x['symbol']:x for x in SNAPSHOT['funding']}; out=[]
        for row in SNAPSHOT['spot']:
            sym=row['symbol']
            if sym not in symbols:continue
            f=fm.get(sym,{}); mark=float(f.get('markPrice',row['lastPrice'])); idx=float(f.get('indexPrice',row['lastPrice'])); rate=float(f.get('lastFundingRate',.0001))*100
            out.append(MarketQuote(sym,float(row['lastPrice']),float(row['priceChangePercent']),float(row['quoteVolume']),float(row['highPrice']),float(row['lowPrice']),rate,mark,idx,self._candle(SNAPSHOT['klines_1h'].get(sym,[])),self._candle(SNAPSHOT['klines_4h'].get(sym,[])),rate*1095,(mark-idx)/idx*100 if idx else None, float(250000000+len(out)*31000000),1.12+len(out)*.08,"Offline Snapshot"))
        fg=FearGreedIndex(14,"Extreme Fear","1797811200",1)
        news=tuple(NewsItem(x["title"],x["link"],x["source"],x["published_at"]) for x in SNAPSHOT.get("news",[]))
        return MarketSnapshot(tuple(out),True,"Offline Snapshot", "2026-12-19T05:42:00+00:00",reason,"Offline Snapshot",fg,news)
    def _okx(self,symbols):
        root="https://www.okx.com/api/v5"; data=self._get(root+"/market/tickers",{"instType":"SPOT"})['data']; mp={x['instId']:x for x in data}; out=[]
        def der(sym):
            base=sym[:-4]; inst=base+"-USDT"; swap=inst+"-SWAP"
            def get(path,params):
                try:return self._get(root+path,params).get('data',[])
                except Exception:return []
            with ThreadPoolExecutor(max_workers=6) as p:
                fs=[p.submit(get,"/public/funding-rate",{"instId":swap}),p.submit(get,"/public/open-interest",{"instType":"SWAP","instId":swap}),p.submit(get,"/public/mark-price",{"instType":"SWAP","instId":swap}),p.submit(get,"/market/index-tickers",{"instId":inst}),p.submit(get,"/rubik/stat/contracts/long-short-account-ratio",{"ccy":base,"period":"1H"}),p.submit(get,"/market/candles",{"instId":inst,"bar":"1H","limit":"48"}),p.submit(get,"/market/candles",{"instId":inst,"bar":"4H","limit":"48"})]; vals=[f.result() for f in fs]
            funding=vals[0][0] if vals[0] else {}; oi=vals[1][0] if vals[1] else {}; mark=float(vals[2][0]['markPx']) if vals[2] else None; idx=float(vals[3][0]['idxPx']) if vals[3] else None
            rate=float(funding['fundingRate'])*100 if funding else None; ls=float(vals[4][0][1]) if vals[4] else None
            return mark,idx,rate,float(oi['oiUsd']) if oi.get('oiUsd') else None,ls,vals[5],vals[6]
        with ThreadPoolExecutor(max_workers=min(8,len(symbols) or 1)) as p: derivs=dict(zip(symbols,p.map(der,symbols)))
        for sym in symbols:
            base=sym[:-4]; row=mp.get(base+'-USDT')
            if not row:continue
            price=float(row['last']); change=(price-float(row['open24h']))/float(row['open24h'])*100; mark,idx,rate,oi,ls,c1,c4=derivs[sym]
            out.append(MarketQuote(sym,price,change,float(row['volCcy24h']),float(row['high24h']),float(row['low24h']),rate,mark,idx,self._candle(c1),self._candle(c4),rate*1095 if rate is not None else None,(mark-idx)/idx*100 if mark is not None and idx else None,oi,ls,"OKX"))
        if not out:raise ValueError("OKX returned no requested symbols")
        return MarketSnapshot(tuple(out),False,"live",datetime.now(timezone.utc).isoformat(),None,"OKX",fetch_fear_greed(self.session),fetch_news(self.session))
    def fetch(self,symbols=DEFAULT_SYMBOLS,force_demo=False):
        symbols=tuple(parse_custom_symbols("",symbols))
        if force_demo:return self._demo(symbols)
        try:
            spot=None
            for base in self.base_urls:
                try:spot=self._get(base.rstrip('/')+"/api/v3/ticker/24hr",{"symbols":json.dumps(list(symbols),separators=(',',':'))});break
                except Exception:continue
            if spot is not None:
                fund=self._get("https://fapi.binance.com/fapi/v1/premiumIndex"); fm={x['symbol']:x for x in fund if x.get('symbol') in symbols} if isinstance(fund,list) else {}
                if not all(s in fm and fm[s].get('markPrice') and fm[s].get('indexPrice') for s in symbols):raise ValueError("partial Binance derivatives")
                def detail(s):
                    oi=self._get("https://fapi.binance.com/fapi/v1/openInterest",{"symbol":s})
                    ls=self._get("https://fapi.binance.com/futures/data/globalLongShortAccountRatio",{"symbol":s,"period":"1h","limit":1})
                    candles={i:self._get(self.base_urls[0].rstrip('/')+"/api/v3/klines",{"symbol":s,"interval":i,"limit":48}) for i in ("1h","4h")}
                    if not ls or not oi.get("openInterest"):raise ValueError("partial Binance derivatives")
                    spot_price=float(next(x["lastPrice"] for x in spot if x["symbol"]==s))
                    return float(oi["openInterest"])*spot_price,float(ls[0]["longShortRatio"]),candles
                with ThreadPoolExecutor(max_workers=min(8,len(symbols) or 1)) as pool: details=dict(zip(symbols,pool.map(detail,symbols)))
                quotes=[]
                for r in spot:
                    s=r['symbol']; f=fm[s]; rate=float(f['lastFundingRate'])*100; mark=float(f['markPrice']); idx=float(f['indexPrice']); oi,ls,cs=details[s]
                    quotes.append(MarketQuote(s,float(r['lastPrice']),float(r['priceChangePercent']),float(r['quoteVolume']),float(r['highPrice']),float(r['lowPrice']),rate,mark,idx,self._candle(cs['1h']),self._candle(cs['4h']),rate*1095,(mark-idx)/idx*100 if idx else None,oi,ls,"Binance"))
                return MarketSnapshot(tuple(quotes),False,"live",datetime.now(timezone.utc).isoformat(),None,"Binance",fetch_fear_greed(self.session),fetch_news(self.session))
        except Exception as exc: reason=str(exc)
        try:return self._okx(symbols)
        except Exception as exc:return self._demo(symbols,f"Binance and OKX unavailable: {exc}")

def fetch_market_data(symbols=DEFAULT_SYMBOLS,force_demo=False,**kwargs):return BinanceClient(**kwargs).fetch(symbols,force_demo)
