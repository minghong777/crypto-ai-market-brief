"""Deterministic market summaries and threshold alerts."""
from dataclasses import dataclass
from .binance_client import MarketQuote, MarketSnapshot
@dataclass(frozen=True)
class Alert:
    symbol:str; type:str; severity:str; value:float; threshold:float; message:dict[str,str]
@dataclass(frozen=True)
class MarketAnalytics:
    gainers:int; losers:int; unchanged:int; total_quote_volume:float; average_funding_rate_pct:float|None
    top_gainers:tuple[MarketQuote,...]; top_losers:tuple[MarketQuote,...]; alerts:tuple[Alert,...]
    top_movers:tuple[MarketQuote,...]=(); average_annualized_funding_pct:float|None=None
    total_open_interest_usd:float|None=None; average_long_short_ratio:float|None=None
def funding_crowding_regime(avg_funding_8h_pct):
    if avg_funding_8h_pct is not None and avg_funding_8h_pct>=.03:return "crowded_longs","Crowded Longs (Elevated Funding) / 多頭擁擠（資金費率偏高）"
    if avg_funding_8h_pct is not None and avg_funding_8h_pct<=-.01:return "crowded_shorts","Crowded Shorts (Negative Funding) / 空頭擁擠（負資金費率）"
    return "neutral","Neutral / Balanced / 中性／多空平衡"
def volatility_range_pct(q):return (q.high-q.low)/q.low*100 if q.low>0 else 0.
def analyze_market(snapshot,move_threshold=5.,funding_threshold=.03,volatility_threshold=8.):
    qs=snapshot.quotes; ups=[q for q in qs if q.price_change_pct>0]; downs=[q for q in qs if q.price_change_pct<0]; rates=[q.funding_rate_pct for q in qs if q.funding_rate_pct is not None]; annual=[q.annualized_funding_pct for q in qs if q.annualized_funding_pct is not None]; oi=[q.open_interest_usd for q in qs if q.open_interest_usd is not None]; ls=[q.long_short_ratio for q in qs if q.long_short_ratio is not None]; alerts=[]
    for q in qs:
        move= f"{q.symbol}：24 小時漲跌幅為 {q.price_change_pct:+.2f}%（門檻 {move_threshold:.2f}%）。"
        funding= f"{q.symbol}：資金費率為 {q.funding_rate_pct or 0:+.4f}%（門檻 ±{funding_threshold:.4f}%）。"
        volatility= f"{q.symbol}：24 小時高低價區間為 {volatility_range_pct(q):.2f}%（門檻 {volatility_threshold:.2f}%）。"
        for typ,val,threshold,msg,zh_msg in [("large_move",abs(q.price_change_pct),move_threshold,f"{q.symbol}: 24h move is {q.price_change_pct:+.2f}% (threshold {move_threshold:.2f}%).",move),("extreme_funding",abs(q.funding_rate_pct or 0),funding_threshold,f"{q.symbol}: Funding rate is {q.funding_rate_pct or 0:+.4f}% (threshold ±{funding_threshold:.4f}%).",funding),("high_volatility",volatility_range_pct(q),volatility_threshold,f"{q.symbol}: 24h high-low range is {volatility_range_pct(q):.2f}% (threshold {volatility_threshold:.2f}%).",volatility)]:
            if val>=threshold:alerts.append(Alert(q.symbol,typ,"high" if val>=threshold*1.5 else "medium",val,threshold,{"en":msg,"zh":zh_msg}))
    return MarketAnalytics(len(ups),len(downs),len(qs)-len(ups)-len(downs),sum(q.quote_volume for q in qs),sum(rates)/len(rates) if rates else None,tuple(sorted(ups,key=lambda q:q.price_change_pct,reverse=True)[:3]),tuple(sorted(downs,key=lambda q:q.price_change_pct)[:3]),tuple(alerts),tuple(sorted(qs,key=lambda q:abs(q.price_change_pct),reverse=True)[:3]),sum(annual)/len(annual) if annual else None,sum(oi) if oi else None,sum(ls)/len(ls) if ls else None)
