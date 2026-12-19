"""OpenAI-compatible daily market brief with a deterministic preview fallback."""
from __future__ import annotations
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any
from .analytics import MarketAnalytics, analyze_market
from .binance_client import MarketSnapshot

HEADINGS = {
 "en": ["Market Overview", "Key Movers & Funding Sentiment", "Risk & Anomaly Alerts", "Client & BD Talking Points"],
 "zh": ["市場總覽", "焦點幣種與資金費率情緒", "異常波動與風險提醒", "客戶溝通與業務切入點"]
}
ALERT_LABELS = {
 "large_move": {"en": "Large 24h Move", "zh": "24 小時大幅波動"},
 "extreme_funding": {"en": "Extreme Funding", "zh": "資金費率異常"},
 "high_volatility": {"en": "High Volatility", "zh": "高波動區間"},
}

def _timestamp(snapshot: MarketSnapshot) -> str:
    try:
        return datetime.fromisoformat(snapshot.fetched_at).astimezone(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M (台北時間 / Taipei)")
    except (ValueError, TypeError):
        return snapshot.fetched_at

def _bd_points(a: MarketAnalytics, lang: str) -> str:
    mover = a.top_gainers[0] if a.top_gainers else (a.top_losers[0] if a.top_losers else None)
    move = f"{mover.symbol} {mover.price_change_pct:+.2f}%" if mover else ("no price movers" if lang == "en" else "目前無明顯漲跌幣種")
    funding = a.average_funding_rate_pct
    if funding is None:
        sentiment = "funding unavailable" if lang == "en" else "資金費率資料不可用"
    elif funding > 0:
        sentiment = f"positive ({funding:+.4f}%; longs paying, potentially crowded long)" if lang == "en" else f"資金費率為正（{funding:+.4f}%；多方付費，可能偏多擁擠）"
    elif funding < 0:
        sentiment = f"negative ({funding:+.4f}%; shorts paying, potentially crowded short)" if lang == "en" else f"資金費率為負（{funding:+.4f}%；空方付費，可能偏空擁擠）"
    else:
        sentiment = "funding is near neutral" if lang == "en" else "資金費率接近中性"
    if lang == "en":
        return (f"1. {move} is the leading 24h mover; {a.gainers} of {a.gainers+a.losers+a.unchanged} assets advanced. Ask clients how they distinguish broad participation from a move concentrated in a few names.\n"
                f"2. Average funding is {sentiment}. Ask how the team monitors leverage and funding exposure across venues.\n"
                f"3. There are {len(a.alerts)} active threshold alerts. Offer to compare alert thresholds and reporting cadence with the client's monitoring workflow.")
    return (f"1. {move} 為 24 小時主要波動幣種；{a.gainers} 個資產上漲。可詢問客戶如何判斷市場參與度是全面擴大或集中於少數幣種。\n"
            f"2. 平均{sentiment}。可了解團隊如何跨平台監控槓桿與資金費率曝險。\n"
            f"3. 目前有 {len(a.alerts)} 個門檻警示。可討論警示門檻及報告頻率如何配合客戶的監控流程。")

def _preview(snapshot: MarketSnapshot, lang: str, analytics: MarketAnalytics | None = None, failure_note: str | None = None) -> str:
    lang = "zh" if lang == "zh" else "en"
    a = analytics or analyze_market(snapshot)
    quotes = snapshot.quotes
    list_separator = ", " if lang == "en" else "、"
    leaders = list_separator.join(f"{q.symbol} {q.price_change_pct:+.2f}%" for q in a.top_gainers) or "—"
    laggards = list_separator.join(f"{q.symbol} {q.price_change_pct:+.2f}%" for q in a.top_losers) or "—"
    if a.gainers == 0:
        leader_label = "Top 24h performers (all non-positive)" if lang == "en" else "相對較佳（皆未上漲）"
    else:
        leader_label = "Top 24h gainers" if lang == "en" else "24 小時漲幅領先"
    if a.losers == 0:
        laggard_label = "Lowest performers (all still positive)" if lang == "en" else "相對較弱（仍為上漲）"
    else:
        laggard_label = "Largest decliners" if lang == "en" else "跌幅較大"
    alerts = "\n".join(f"- **{x.symbol} · {ALERT_LABELS.get(x.type, {}).get(lang, x.type)}** — {x.message[lang]}" for x in a.alerts) or ("- No configured anomalies detected." if lang == "en" else "- 未觸發目前設定的異常門檻。")
    avg = "N/A" if a.average_funding_rate_pct is None else f"{a.average_funding_rate_pct:+.4f}%"
    if lang == "en":
        sections = [f"Broad market snapshot: {len(quotes)} tracked assets; {a.gainers} gainers, {a.losers} decliners, {a.unchanged} unchanged. Combined 24h quote volume: ${a.total_quote_volume:,.0f} USDT.",
          f"{leader_label}: {leaders}. {laggard_label}: {laggards}. Average available funding rate: {avg}.", alerts, _bd_points(a, lang)]
        disclaimer = "This brief is informational and is not investment advice."
        hint = "add an OpenAI-compatible API key for live LLM synthesis."
        label = f"Preview mode: built-in structured brief — {hint}" if not failure_note else f"LLM synthesis failed ({failure_note}); showing the built-in structured brief. {hint}"
        source = "Demo snapshot" if snapshot.is_demo else "Live market data"
        metadata = f"**Timestamp:** {_timestamp(snapshot)}  \n**Data source:** {source}"
    else:
        sections = [f"目前追蹤 {len(quotes)} 個資產：上漲 {a.gainers} 個、下跌 {a.losers} 個、持平 {a.unchanged} 個。24 小時成交額合計約 ${a.total_quote_volume:,.0f} USDT。",
          f"{leader_label}：{leaders}。{laggard_label}：{laggards}。可取得資金費率平均值：{avg}。", alerts, _bd_points(a, lang)]
        disclaimer = "本摘要僅供資訊參考，不構成投資建議。"
        hint = "加入 OpenAI 相容 API 金鑰即可使用即時 LLM 綜整。"
        label = f"預覽模式：內建結構化摘要；{hint}" if not failure_note else f"LLM 綜整失敗（{failure_note}），以下顯示內建結構化摘要。{hint}"
        source = "示範資料快照" if snapshot.is_demo else "即時市場資料"
        metadata = f"**資料時間：** {_timestamp(snapshot)}  \n**資料來源：** {source}"
    lines = [f"# {'Crypto AI Market Brief' if lang == 'en' else '加密市場 AI 日報'}", "", metadata, "", f"> {label}", ""]
    for heading, body in zip(HEADINGS[lang], sections): lines.extend([f"## {heading}", "", body, ""])
    lines.append(f"_{disclaimer}_")
    return "\n".join(lines)

def _has_headings(text: str, lang: str) -> bool:
    return all(f"## {heading}" in text for heading in HEADINGS[lang])

def generate_brief(snapshot: MarketSnapshot, lang: str = "en", api_key: str | None = None,
                   base_url: str | None = None, model: str | None = None,
                   client: Any = None, analytics: MarketAnalytics | None = None,
                   move_threshold: float = 5.0, funding_threshold: float = 0.03,
                   volatility_threshold: float = 8.0) -> str:
    lang = "zh" if lang == "zh" else "en"
    analytics = analytics or analyze_market(snapshot, move_threshold, funding_threshold, volatility_threshold)
    key = api_key or os.getenv("OPENAI_API_KEY")
    if not key: return _preview(snapshot, lang, analytics)
    base_url = base_url or os.getenv("OPENAI_BASE_URL")
    model = model or os.getenv("OPENAI_MODEL") or "gpt-4o-mini"
    try:
        if client is None:
            from openai import OpenAI
            client = OpenAI(api_key=key, base_url=base_url, timeout=20.0, max_retries=0)
        numbers = [{"symbol":q.symbol,"price":q.price,"change_pct":q.price_change_pct,"quote_volume":q.quote_volume,"funding_rate_pct":q.funding_rate_pct,"high":q.high,"low":q.low} for q in snapshot.quotes]
        response = client.chat.completions.create(model=model, messages=[
            {"role":"system","content":f"Write a concise four-section daily crypto market brief in {'Traditional Chinese (Taiwan)' if lang == 'zh' else 'English'} using only provided numbers. Include exactly these required headings: {HEADINGS[lang]}. No external facts or forecasts; add informational disclaimer."},
            {"role":"user","content":f"Timestamp: {_timestamp(snapshot)}. Source: {'demo snapshot' if snapshot.is_demo else 'live Binance data'}. Numbers: {numbers}\nBuilt-in data grounded brief:\n{_preview(snapshot,lang,analytics)}"}], temperature=0.2)
        content = response.choices[0].message.content
        if not content: raise ValueError("Empty model response")
        result = str(content).replace(key, "[REDACTED]")
        if not _has_headings(result, lang): return _preview(snapshot, lang, analytics, "missing required sections" if lang == "en" else "缺少必要章節")
        label = "AI-generated brief (LLM)" if lang == "en" else "AI 生成摘要（LLM）"
        source = "Demo snapshot" if snapshot.is_demo else "Live market data"
        if lang == "en":
            metadata = f"**Timestamp:** {_timestamp(snapshot)}  \n**Data source:** {source}"
        else:
            source = "示範資料快照" if snapshot.is_demo else "即時市場資料"
            metadata = f"**資料時間：** {_timestamp(snapshot)}  \n**資料來源：** {source}"
        result = f"> {label}\n\n{metadata}\n\n{result}"
        return result.replace(key, "[REDACTED]")
    except Exception:
        return _preview(snapshot, lang, analytics, "request failed" if lang == "en" else "請求失敗")
