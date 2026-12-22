"""Rule-based bilingual market brief and client-ready Web3 BD copy."""
from dataclasses import dataclass
from .analytics import analyze_market, funding_crowding_regime
from .binance_client import MarketSnapshot
HEADINGS={"en":["Market Overview","Key Movers & Funding Sentiment","Risk & Anomaly Alerts","Client & BD Talking Points"],"zh":["市場總覽","焦點幣種與資金費率情緒","異常波動與風險提醒","客戶溝通與業務切入點"]}
@dataclass(frozen=True)
class BriefBundle:
    full_brief:str; vip_message:str; koc_post:str
def generate_brief(snapshot,lang="en",api_key=None,base_url=None,model=None,client=None,analytics=None,move_threshold=5.,funding_threshold=.03,volatility_threshold=8.):
    zh=lang=="zh"; a=analytics or analyze_market(snapshot,move_threshold,funding_threshold,volatility_threshold); q=snapshot.quotes
    up=", ".join(f"{x.symbol} {x.price_change_pct:+.2f}%" for x in a.top_gainers) or ("No gainers" if not zh else "沒有上漲幣種")
    down=", ".join(f"{x.symbol} {x.price_change_pct:+.2f}%" for x in a.top_losers) or ("No decliners" if not zh else "沒有下跌幣種")
    mover=a.top_movers[0] if a.top_movers else None
    fg=snapshot.fear_greed
    regime,label=funding_crowding_regime(a.average_funding_rate_pct)
    labels={"crowded_longs":("Crowded Longs (Elevated Funding)","多頭擁擠（資金費率偏高）"),"crowded_shorts":("Crowded Shorts (Negative Funding)","空頭擁擠（負資金費率）"),"neutral":("Neutral / Balanced","中性／多空平衡")}
    label = labels[regime][1 if zh else 0]
    fg_labels={"Extreme Fear":"極度恐懼","Fear":"恐懼","Neutral":"中性","Greed":"貪婪","Extreme Greed":"極度貪婪"}
    if zh:
        overview=f"追蹤 {len(q)} 個資產：上漲 {a.gainers}、下跌 {a.losers}、持平 {a.unchanged}。24 小時成交額 ${a.total_quote_volume:,.0f} USDT。"
        movers=f"漲幅領先：{up}；跌幅較大：{down}。最大絕對波動：{mover.symbol+' '+format(mover.price_change_pct,'+.2f')+'%' if mover else '—'}。"
        deriv=f"8 小時平均資金費率 {a.average_funding_rate_pct if a.average_funding_rate_pct is not None else 0:+.4f}%；年化 {a.average_annualized_funding_pct if a.average_annualized_funding_pct is not None else 0:+.2f}%；{label}。總未平倉量 ${a.total_open_interest_usd or 0:,.0f}；平均多空帳戶比 {a.average_long_short_ratio or 0:.2f}。"
        sent=f"恐懼貪婪指數：{fg.value}（{fg_labels.get(fg.label,fg.label)}），較昨日 {fg.delta:+d}。" if fg else "恐懼貪婪指數目前不可用。"
        alerts="\n".join("- "+x.message['zh'] for x in a.alerts) or "- 目前沒有觸發門檻警示。"
        news="\n".join(f"- [{x.title}]({x.link})（{"離線示範" if x.source == "Offline demo" else x.source}）" for x in snapshot.news[:2]) or "- 暫無可用新聞標題。"
        return f"# 加密市場每日簡報\n\n## 市場總覽\n{overview}\n\n## 市場廣度與焦點\n{movers}\n\n## 衍生品部位\n{deriv}\n\n## 市場情緒\n{sent}\n\n## 新聞催化劑\n{news}\n\n## 風險提醒\n{alerts}\n\n> 僅供資訊參考，不構成投資建議。"
    overview=f"{len(q)} tracked assets: {a.gainers} gainers, {a.losers} decliners, {a.unchanged} unchanged. Combined 24h quote volume: ${a.total_quote_volume:,.0f} USDT."
    movers=f"Top gainers: {up}; largest decliners: {down}. Largest absolute mover: {mover.symbol+' '+format(mover.price_change_pct,'+.2f')+'%' if mover else '—'}."
    deriv=f"Average 8h funding {a.average_funding_rate_pct if a.average_funding_rate_pct is not None else 0:+.4f}%; annualized {a.average_annualized_funding_pct if a.average_annualized_funding_pct is not None else 0:+.2f}%; {label}. Total open interest ${a.total_open_interest_usd or 0:,.0f}; average long/short account ratio {a.average_long_short_ratio or 0:.2f}."
    sent=f"Fear & Greed: {fg.value} ({fg.label}), day-over-day {fg.delta:+d}." if fg else "Fear & Greed data unavailable."
    alerts="\n".join("- "+x.message['en'] for x in a.alerts) or "- No configured threshold alerts."
    news="\n".join(f"- [{x.title}]({x.link}) ({"Offline demo" if x.source == "Offline demo" else x.source})" for x in snapshot.news[:2]) or "- No current headlines available."
    return f"# Crypto Market & Derivatives Brief\n\n## Market Overview\n{overview}\n\n## Breadth & Movers\n{movers}\n\n## Derivatives Positioning\n{deriv}\n\n## Sentiment\n{sent}\n\n## News Catalysts\n{news}\n\n## Risk Alerts\n{alerts}\n\n> Informational only; not investment advice."
def generate_brief_bundle(snapshot,lang="en",**kwargs):
    zh=lang=="zh"; a=analyze_market(snapshot,kwargs.get('move_threshold',5.),kwargs.get('funding_threshold',.03),kwargs.get('volatility_threshold',8.)); brief=generate_brief(snapshot,lang,analytics=a,**kwargs); top=a.top_movers[0] if a.top_movers else None; move=f"{top.symbol} {top.price_change_pct:+.2f}%" if top else ("無" if zh else "Unavailable"); funding=a.average_funding_rate_pct or 0; q=next((x for x in snapshot.quotes if x.symbol=="BTCUSDT"),snapshot.quotes[0] if snapshot.quotes else None); btc=(f"{q.symbol} ${q.price:,.2f} ({q.price_change_pct:+.2f}%)" if q else ("無報價" if zh else "No quote")); breadth=f"{a.gainers} 漲 / {a.losers} 跌 / {a.unchanged} 平" if zh else f"{a.gainers} up / {a.losers} down / {a.unchanged} flat"; oi=f"${a.total_open_interest_usd/1e9:.2f}B" if a.total_open_interest_usd is not None and a.total_open_interest_usd>=1e9 else (f"${a.total_open_interest_usd/1e6:.2f}M" if a.total_open_interest_usd is not None else ("無資料" if zh else "Unavailable")); annual=a.average_annualized_funding_pct or 0; fg=snapshot.fear_greed; fg_labels={'Extreme Fear':'極度恐懼','Fear':'恐懼','Neutral':'中性','Greed':'貪婪','Extreme Greed':'極度貪婪'}; fgl=fg_labels.get(fg.label,fg.label) if zh and fg else (fg.label if fg else ''); sentiment=(f"恐懼貪婪 {fg.value}（{fgl}）" if zh else f"Fear & Greed {fg.value} ({fgl})") if fg else ("恐懼貪婪指數無資料" if zh else "Fear & Greed unavailable");
    if zh:
        common=f"BTC／代表報價 {btc}｜市場廣度 {breadth}｜最大波動 {move}｜8h 資金費率 {funding:+.4f}%｜年化 {annual:+.2f}%｜總未平倉量 {oi}｜{sentiment}"
        vip=f"市場快訊｜{common}。目前有 {len(a.alerts)} 項風險警示。您目前最關注哪個部位或風險？"
        koc=f"今日市場觀察｜{common}。你認為目前槓桿部位偏向多頭還是空頭？歡迎留言分享你的判斷。"
    else:
        common=f"BTC / reference quote {btc} | Market breadth {breadth} | Largest mover {move} | 8h funding {funding:+.4f}% | Annualized {annual:+.2f}% | Total OI {oi} | {sentiment}"
        vip=f"Market check-in | {common}. {len(a.alerts)} threshold alerts are active. Which exposure or risk are you watching most closely today?"
        koc=f"Daily crypto pulse | {common}. Which side looks more crowded to you right now, and what are you watching next? Share your read below."
    return BriefBundle(brief,vip,koc)
