from __future__ import annotations
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from src.binance_client import DEFAULT_SYMBOLS, BinanceClient, parse_custom_symbols
from src.analytics import analyze_market, funding_crowding_regime
from src.ai_brief import generate_brief_bundle

st.set_page_config(page_title='Crypto Market & Web3 BD',page_icon='📊',layout='wide')
st.markdown('''<style>.block-container{padding-top:1.4rem}.provider{border-radius:20px;padding:7px 13px;background:#e9f4ef;color:#087443;font-weight:650;display:inline-block}</style>''',unsafe_allow_html=True)
SUGGESTIONS=['SUI','TON','ARB','OP','NEAR','PEPE','AAVE','UNI','APT','SEI']
@st.cache_data(ttl=120,show_spinner=False)
def load_data(symbols,demo): return BinanceClient().fetch(symbols,force_demo=demo)
with st.sidebar:
    st.title('Market controls')
    selected=st.multiselect('Watchlist',list(DEFAULT_SYMBOLS),default=list(DEFAULT_SYMBOLS),format_func=lambda x:x.removesuffix('USDT'))
    adds=st.multiselect('Quick add',SUGGESTIONS)
    custom=st.text_input('Custom symbols',placeholder='SUI, WIF, FET')
    symbols=parse_custom_symbols(custom,tuple(selected)+tuple(x+'USDT' for x in adds))
    lang=st.selectbox('Brief language',['English','繁體中文']); language='en' if lang=='English' else 'zh'
    st.subheader('Alert thresholds')
    move=st.number_input('24h move %',value=5.,min_value=0.1); fund=st.number_input('Funding 8h %',value=.03,min_value=0.001,format='%.3f'); vol=st.number_input('Volatility range %',value=8.,min_value=.1)
    demo=st.toggle('Demo mode',False)
    if st.button('Refresh',use_container_width=True): load_data.clear()
    with st.expander('Optional: Enhance with OpenAI-compatible LLM'):
        api_key=st.text_input('API key',type='password'); base_url=st.text_input('Base URL'); model=st.text_input('Model',value='gpt-4o-mini')

snapshot=load_data(tuple(symbols),demo)
a=analyze_market(snapshot,move,fund,vol)
regime,label=funding_crowding_regime(a.average_funding_rate_pct)
label = label.split(" / ", 1)[1 if language == 'zh' else 0]
bundle=generate_brief_bundle(snapshot,language)
status='Offline Demo Snapshot' if snapshot.is_demo else f"Live Data · {snapshot.provider}"
st.title('Daily Crypto Trading & Web3 BD Brief')
st.markdown(f'<span class="provider">{status}</span> &nbsp; Refreshed {snapshot.fetched_at}',unsafe_allow_html=True)
quotes={q.symbol:q for q in snapshot.quotes}; btc=quotes.get('BTCUSDT'); eth=quotes.get('ETHUSDT'); fg=snapshot.fear_greed
cols=st.columns(6)
def metric(i,title,value,delta=None): cols[i].metric(title,value,delta)
metric(0,'BTC',f"${btc.price:,.2f}" if btc else '—',f'{btc.price_change_pct:+.2f}%' if btc else None)
metric(1,'ETH',f"${eth.price:,.2f}" if eth else '—',f'{eth.price_change_pct:+.2f}%' if eth else None)
metric(2,'Breadth',f'{a.gainers} / {a.losers}','gainers / losers')
metric(3,'Fear & Greed',f'{fg.value} · {fg.label}' if fg else 'Unavailable',f'{fg.delta:+d} vs yesterday' if fg and fg.delta is not None else None)
metric(4,'Annualized Funding',f'{a.average_annualized_funding_pct:+.2f}%' if a.average_annualized_funding_pct is not None else '—',label.split(' / ')[0])
metric(5,'Active Alerts',str(len(a.alerts)))
st.subheader('Market & Derivatives Overview')
def compact_usd(value):
    if value is None: return '—'
    amount=float(value)
    for scale,suffix in ((1e12,'T'),(1e9,'B'),(1e6,'M'),(1e3,'K')):
        if abs(amount)>=scale: return f"${amount/scale:.2f}{suffix}"
    return f"${amount:,.2f}"
def smart_price(value):
    if value is None: return '—'
    return f"${value:,.2f}" if abs(value)>=1 else (f"${value:.4f}" if abs(value)>=.0001 else f"${value:.8f}")
rows=[{'Symbol':q.symbol,'Price':smart_price(q.price),'24h (%)':f'{q.price_change_pct:+.2f}%' if q.price_change_pct is not None else '—','Funding 8h (%)':f'{q.funding_rate_pct:+.4f}%' if q.funding_rate_pct is not None else '—','Annualized Funding (%)':f'{q.annualized_funding_pct:+.2f}%' if q.annualized_funding_pct is not None else '—','Basis (%)':f'{q.basis_pct:+.4f}%' if q.basis_pct is not None else '—','Open Interest':compact_usd(q.open_interest_usd),'Long/Short Ratio':f'{q.long_short_ratio:.2f}x' if q.long_short_ratio is not None else '—','24h Volume':compact_usd(q.quote_volume)} for q in snapshot.quotes]
df=pd.DataFrame(rows)
if not df.empty: st.dataframe(df,width='stretch',hide_index=True)
st.subheader('Daily Brief & Web3 BD Copy')
t1,t2,t3=st.tabs(['Full Market Brief','VIP Client Quick Message','KOC / Community Post'])
with t1:
    st.markdown(bundle.full_brief); st.download_button('Download Markdown',bundle.full_brief,file_name='daily_market_brief.md',mime='text/markdown')
with t2: st.code(bundle.vip_message,language=None)
with t3: st.code(bundle.koc_post,language=None)
left,right=st.columns(2)
with left:
    st.subheader('24h Performance & Funding')
    if not df.empty:
        chart_rows=[{'Symbol':q.symbol,'24h (%)':q.price_change_pct,'Annualized Funding (%)':q.annualized_funding_pct} for q in snapshot.quotes]
        chart=pd.DataFrame(chart_rows).melt(id_vars='Symbol',value_vars=['24h (%)','Annualized Funding (%)'],var_name='Metric',value_name='Percent').dropna()
        fig=px.bar(chart,x='Symbol',y='Percent',color='Metric',barmode='group'); fig.update_layout(yaxis_title='Percent (%)',legend_title_text='')
        st.plotly_chart(fig,use_container_width=True)
with right:
    st.subheader('Candlesticks')
    if snapshot.quotes:
        symbol=st.selectbox('Chart symbol',[q.symbol for q in snapshot.quotes]); interval=st.radio('Interval',['1h','4h'],horizontal=True)
        q=quotes[symbol]; candles=q.candles_1h if interval=='1h' else q.candles_4h
        if candles:
            cdf=pd.DataFrame([{'time':pd.to_datetime(c.open_time,unit='ms',utc=True),'open':c.open,'high':c.high,'low':c.low,'close':c.close} for c in candles])
            fig=go.Figure(go.Candlestick(x=cdf.time,open=cdf.open,high=cdf.high,low=cdf.low,close=cdf.close)); fig.update_layout(height=360,xaxis_rangeslider_visible=False,margin=dict(l=0,r=0,t=10,b=0)); st.plotly_chart(fig,use_container_width=True)
        else: st.info('Candle history unavailable for this symbol.')
news_col,alert_col=st.columns(2)
with news_col:
    st.subheader('Live Crypto News')
    if snapshot.news:
        for n in snapshot.news: st.markdown(f"- [{n.title}]({n.link}) · {n.source} · {n.published_at}")
    else: st.caption('Headlines unavailable; market data remains available.')
with alert_col:
    st.subheader('Active Risk Alerts')
    if a.alerts:
        for alert in a.alerts: st.warning(f"{alert.symbol} · {alert.type}: {alert.message[language]}")
    else: st.success('No active threshold alerts.')
st.download_button('Download CSV',df.to_csv(index=False),file_name='market_snapshot.csv',mime='text/csv',disabled=df.empty)
