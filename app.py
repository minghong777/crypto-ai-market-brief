"""Interactive Streamlit dashboard for the bundled crypto market monitor."""
from __future__ import annotations
import os
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from datetime import datetime
from zoneinfo import ZoneInfo
from src.binance_client import DEFAULT_SYMBOLS, MarketSnapshot, fetch_market_data
from src.analytics import analyze_market
from src.ai_brief import generate_brief

st.set_page_config(page_title="Crypto AI Market Brief", page_icon="📊", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.7rem;max-width:1440px}.hero{padding:1.2rem 1.5rem;border-radius:16px;background:linear-gradient(120deg,#101a35,#172d55);color:#fff;margin-bottom:1rem}.badge{display:inline-block;padding:.3rem .65rem;border-radius:999px;background:#203b60;color:#d8eaff;font-size:.82rem}
[data-testid="stMetric"]{background:#f7f9fc;border:1px solid #e8edf4;padding:14px 16px;border-radius:12px}
</style>""", unsafe_allow_html=True)

@st.cache_data(ttl=60, show_spinner=False)
def _cached_data(symbols: tuple[str, ...], demo: bool) -> MarketSnapshot:
    return fetch_market_data(symbols, force_demo=demo)

st.sidebar.title("Market Monitor")
selected = st.sidebar.multiselect("Watchlist", DEFAULT_SYMBOLS, default=list(DEFAULT_SYMBOLS))
move_threshold = st.sidebar.slider("Large move alert (%)", 1.0, 20.0, 5.0, 0.5)
funding_threshold = st.sidebar.slider("Funding alert (%)", 0.005, 0.2, 0.03, 0.005)
volatility_threshold = st.sidebar.slider("Volatility range alert (%)", 1.0, 30.0, 8.0, 0.5)
demo_mode = st.sidebar.toggle("Demo Mode", value=False)
api_key = st.sidebar.text_input("OpenAI-compatible API key", type="password", help="Used only for this request; never stored.")
base_url = st.sidebar.text_input("API base URL (optional)", placeholder="https://api.example.com/v1")
model = st.sidebar.text_input("Model (optional)", placeholder="gpt-4o-mini")

def _setting(sidebar_value: str, name: str) -> str | None:
    if sidebar_value:
        return sidebar_value
    try:
        secret_value = st.secrets.get(name)
    except Exception:
        secret_value = None
    return secret_value or os.getenv(name) or None

api_key = _setting(api_key, "OPENAI_API_KEY")
base_url = _setting(base_url, "OPENAI_BASE_URL")
model = _setting(model, "OPENAI_MODEL")
if st.sidebar.button("Refresh market data", use_container_width=True):
    _cached_data.clear()

st.markdown("<div class='hero'><h1 style='margin:0'>Crypto AI Market Brief</h1><p style='margin:.5rem 0 0;color:#d4e0f5'>A clear market pulse for client conversations and market monitoring.</p></div>", unsafe_allow_html=True)
try:
    if not selected:
        st.info("Select at least one symbol in the sidebar to view market data.")
        st.stop()
    snapshot = _cached_data(tuple(selected), demo_mode)
except Exception as exc:
    st.error(f"Market data could not be loaded: {exc}")
    snapshot = fetch_market_data(tuple(selected or DEFAULT_SYMBOLS), force_demo=True)
    st.warning("Showing bundled demo snapshot due to a data loading issue.")

source_label = "Demo Snapshot" if snapshot.is_demo else "Live Binance API"
updated = datetime.fromisoformat(snapshot.fetched_at).astimezone(ZoneInfo("Asia/Taipei")).strftime("%Y-%m-%d %H:%M (台北時間 / Taipei)")
st.markdown(f"<span class='badge'>{source_label}</span> &nbsp; <span style='color:#667085'>Updated {updated}</span>", unsafe_allow_html=True)
if snapshot.fallback_reason:
    captured = updated.split(" (")[0]
    note = (f"Live Binance data unavailable from this host; showing bundled snapshot captured {captured} Taipei."
            if snapshot.is_demo else "Some live Binance fields are unavailable; displaying the available market data.")
    st.caption(note)
analytics = analyze_market(snapshot, move_threshold, funding_threshold, volatility_threshold)
by_symbol = {q.symbol:q for q in snapshot.quotes}
c1,c2,c3,c4 = st.columns(4)
for col, (title, value, delta) in zip((c1,c2,c3,c4), [("BTC", f"${by_symbol['BTCUSDT'].price:,.2f}" if 'BTCUSDT' in by_symbol else "—", f"{by_symbol['BTCUSDT'].price_change_pct:+.2f}%" if 'BTCUSDT' in by_symbol else None), ("ETH", f"${by_symbol['ETHUSDT'].price:,.2f}" if 'ETHUSDT' in by_symbol else "—", f"{by_symbol['ETHUSDT'].price_change_pct:+.2f}%" if 'ETHUSDT' in by_symbol else None), ("Market Breadth", f"{analytics.gainers} ↑  /  {analytics.losers} ↓", None), ("Active Alerts", str(len(analytics.alerts)), None)]):
    col.metric(title, value, delta)

st.subheader("Market snapshot")
rows=[]
for q in snapshot.quotes:
    symbol_alerts=[a for a in analytics.alerts if a.symbol==q.symbol]
    labels={"large_move":"Large 24h Move / 24h 大幅波動","extreme_funding":"Extreme Funding / 資金費率異常","high_volatility":"High Volatility / 高波動區間"}
    rows.append({"Symbol":q.symbol,"Price":q.price,"24h %":q.price_change_pct,"24h Quote Volume":q.quote_volume,"Funding Rate %":q.funding_rate_pct,"Alert":", ".join(labels[a.type] for a in symbol_alerts) if symbol_alerts else "—"})
df=pd.DataFrame(rows)
def change_color(value: float) -> str:
    return "color: #16804a" if value>0 else ("color: #c0392b" if value<0 else "")
if not df.empty:
    st.dataframe(df.style.map(change_color, subset=["24h %"]), width="stretch", hide_index=True,
                 column_config={"Price":st.column_config.NumberColumn(format="$%.4f"),"24h %":st.column_config.NumberColumn(format="%+.2f%%"),"24h Quote Volume":st.column_config.NumberColumn(format="$%.0f"),"Funding Rate %":st.column_config.NumberColumn(format="%+.4f%%")})
if analytics.alerts:
    with st.expander("Alert details / 警示明細"):
        for alert in analytics.alerts:
            label={"large_move":"Large 24h Move / 24 小時大幅波動","extreme_funding":"Extreme Funding / 資金費率異常","high_volatility":"High Volatility / 高波動區間"}.get(alert.type, alert.type)
            st.write(f"**{alert.symbol} · {label}** — {alert.message['en']} / {alert.message['zh']}")

left,right=st.columns([1,1.4])
with left:
    st.subheader("24h price change")
    if not df.empty:
        bar=px.bar(df,x="Symbol",y="24h %",color="24h %",color_continuous_scale=["#d45555","#d8dee9","#31a879"],color_continuous_midpoint=0)
        st.plotly_chart(bar,width="stretch")
with right:
    st.subheader("Price trend")
    chart_symbol=st.selectbox("Symbol",selected,key="chart_symbol")
    interval=st.radio("Interval",["1h","4h"],horizontal=True)
    q=by_symbol.get(chart_symbol)
    candles=(q.candles_1h if interval=="1h" else q.candles_4h) if q else ()
    if candles:
        cdf=pd.DataFrame([{"time":pd.to_datetime(c.open_time,unit="ms",utc=True),"Open":c.open,"High":c.high,"Low":c.low,"Close":c.close} for c in candles])
        fig=go.Figure(go.Candlestick(x=cdf.time,open=cdf.Open,high=cdf.High,low=cdf.Low,close=cdf.Close,name=chart_symbol))
        fig.update_layout(height=400,margin=dict(l=8,r=8,t=8,b=8),xaxis_rangeslider_visible=False)
        st.plotly_chart(fig,width="stretch")
    else:
        st.info("Candlestick history is unavailable for this symbol in the current response.")

st.subheader("AI Daily Brief")
brief_lang=st.selectbox("Brief language",["English","繁體中文"],index=0)
lang="en" if brief_lang=="English" else "zh"
if "brief" not in st.session_state: st.session_state.brief=""
if st.button("Generate Daily Brief",type="primary"):
    with st.spinner("Preparing market brief…"):
        st.session_state.brief=generate_brief(snapshot,lang,api_key=api_key,base_url=base_url,model=model,analytics=analytics)
if st.session_state.brief:
    st.markdown(st.session_state.brief)
    st.download_button("Download Markdown",st.session_state.brief.encode("utf-8"),file_name="crypto_market_brief.md",mime="text/markdown")
st.download_button("Download CSV market snapshot",df.to_csv(index=False).encode("utf-8"),file_name="market_snapshot.csv",mime="text/csv",disabled=df.empty)
