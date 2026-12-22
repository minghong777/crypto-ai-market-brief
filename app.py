from __future__ import annotations
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from email.utils import parsedate_to_datetime
import os
import re
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from src.binance_client import DEFAULT_SYMBOLS, BinanceClient, parse_custom_symbols
from src.analytics import analyze_market, funding_crowding_regime
from src.ai_brief import generate_brief_bundle
from src.i18n import t

st.set_page_config(page_title=t('page_title', st.session_state.get('interface_language','en')), page_icon='📊', layout='wide')
st.markdown('''<style>.block-container{padding-top:1.4rem}.provider{border-radius:20px;padding:7px 13px;background:#e9f4ef;color:#087443;font-weight:650;display:inline-block}</style>''', unsafe_allow_html=True)
SUGGESTIONS=['SUI','TON','ARB','OP','NEAR','PEPE','AAVE','UNI','APT','SEI']
@st.cache_data(ttl=120, show_spinner=False)
def load_data(symbols, demo): return BinanceClient().fetch(symbols, force_demo=demo)
def taipei_time(value):
    try:
        dt=datetime.fromisoformat(value.replace('Z','+00:00'))
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(ZoneInfo('Asia/Taipei')).strftime('%Y/%m/%d %H:%M')
    except Exception: return value or '—'
def news_time(value):
    try: dt=parsedate_to_datetime(value)
    except Exception:
        try: dt=datetime.fromisoformat(value.replace('Z','+00:00'))
        except Exception:return value
    if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(ZoneInfo('Asia/Taipei')).strftime('%Y/%m/%d %H:%M')
def alert_display_message(alert, language):
    return re.sub(rf"^{re.escape(alert.symbol)}\s*[:：]\s*", '', alert.message[language])

with st.sidebar:
    initial_language=st.session_state.get('interface_language','en')
    lang=st.selectbox(t('language',initial_language),['English','繁體中文'],index=0 if initial_language=='en' else 1,key='language_selector')
    language='en' if lang=='English' else 'zh'; st.session_state.interface_language=language
    st.title(t('sidebar',language))
    selected=st.multiselect(t('watchlist',language),list(DEFAULT_SYMBOLS),default=list(DEFAULT_SYMBOLS),format_func=lambda x:x.removesuffix('USDT'),key='watchlist')
    adds=st.multiselect(t('quick_add',language),SUGGESTIONS,key='quick_add')
    custom=st.text_input(t('custom',language),placeholder=t('custom_placeholder',language),help=t('custom_help',language),key='custom_symbols')
    symbols=parse_custom_symbols(custom,tuple(selected)+tuple(x+'USDT' for x in adds))
    st.subheader(t('thresholds',language))
    move=st.number_input(t('move',language),value=5.,min_value=.1,help=t('move_help',language),key='move_threshold')
    fund=st.number_input(t('funding',language),value=.03,min_value=.001,format='%.3f',help=t('funding_help',language),key='funding_threshold')
    vol=st.number_input(t('volatility',language),value=8.,min_value=.1,help=t('volatility_help',language),key='volatility_threshold')
    demo=st.toggle(t('demo',language),value=os.getenv('CRYPTO_BRIEF_DEMO','').lower() in {'1','true','yes'},key='demo_mode')
    if st.button(t('refresh',language),key='refresh_button',width='stretch'): load_data.clear()
    with st.expander(t('llm',language)):
        st.caption(t('llm_note',language)); st.text_input(t('api_key',language),type='password',key='api_key'); st.text_input(t('base_url',language),key='base_url'); st.text_input(t('model',language),value='gpt-4o-mini',key='model')

snapshot=load_data(tuple(symbols),demo)
a=analyze_market(snapshot,move,fund,vol)
bundle=generate_brief_bundle(snapshot,language,move_threshold=move,funding_threshold=fund,volatility_threshold=vol)
if snapshot.is_demo:
    status=t('status_demo',language)
else: status=t('status_live',language,provider=snapshot.provider)
st.title(t('title',language)); st.caption(t('subtitle',language))
st.markdown(f'<span class="provider">{status}</span> &nbsp; {t("updated",language,time=taipei_time(snapshot.fetched_at))}',unsafe_allow_html=True)
if snapshot.is_demo and not demo: st.info(t('fallback',language))
requested=set(symbols); found={q.symbol for q in snapshot.quotes}; missing=sorted(requested-found)
if missing: st.warning(t('offline_symbols' if demo and snapshot.is_demo else 'not_found',language,symbols=', '.join(missing)))
if not requested: st.info(t('empty_watchlist',language))
quotes={q.symbol:q for q in snapshot.quotes}; btc=quotes.get('BTCUSDT'); eth=quotes.get('ETHUSDT'); fg=snapshot.fear_greed
regime,label=funding_crowding_regime(a.average_funding_rate_pct)
crowd=t({'crowded_longs':'crowded_longs','crowded_shorts':'crowded_shorts','neutral':'neutral'}[regime],language)
cols=st.columns(6)
def metric(i,title,value,delta=None): cols[i].metric(t(title,language),value,delta)
metric(0,'btc',f"${btc.price:,.2f}" if btc else '—',f'{btc.price_change_pct:+.2f}%' if btc else None)
metric(1,'eth',f"${eth.price:,.2f}" if eth else '—',f'{eth.price_change_pct:+.2f}%' if eth else None)
metric(2,'breadth',f'{a.gainers} / {a.losers}',t('gainers_losers',language))
fgl={'Extreme Fear':'fear_extreme','Fear':'fear','Neutral':'neutral_fng','Greed':'greed','Extreme Greed':'greed_extreme'}
fg_label=t(fgl.get(fg.label,'unavailable'),language) if fg else ''
metric(3,'sentiment',f'{fg.value} · {fg_label}' if fg else t('unavailable',language),f'{fg.delta:+d} {t("vs_yesterday",language)}' if fg and fg.delta is not None else None)
metric(4,'annual_funding',f'{a.average_annualized_funding_pct:+.2f}%' if a.average_annualized_funding_pct is not None else '—',crowd)
metric(5,'alerts_metric',str(len(a.alerts)))
st.subheader(t('market_overview',language))
def compact_usd(value):
    if value is None:return '—'
    amount=float(value)
    for scale,suffix in ((1e12,'T'),(1e9,'B'),(1e6,'M'),(1e3,'K')):
        if abs(amount)>=scale:return f"${amount/scale:.2f}{suffix}"
    return f"${amount:,.2f}"
def smart_price(value):
    if value is None:return '—'
    return f"${value:,.2f}" if abs(value)>=1 else (f"${value:.4f}" if abs(value)>=.0001 else f"${value:.8f}")
rows=[{t('symbol',language):q.symbol,t('price',language):smart_price(q.price),t('change',language):f'{q.price_change_pct:+.2f}%' if q.price_change_pct is not None else '—',t('funding_8h',language):f'{q.funding_rate_pct:+.4f}%' if q.funding_rate_pct is not None else '—',t('annual_funding_col',language):f'{q.annualized_funding_pct:+.2f}%' if q.annualized_funding_pct is not None else '—',t('basis',language):f'{q.basis_pct:+.4f}%' if q.basis_pct is not None else '—',t('oi',language):compact_usd(q.open_interest_usd),t('ratio',language):f'{q.long_short_ratio:.2f}x' if q.long_short_ratio is not None else '—',t('volume',language):compact_usd(q.quote_volume)} for q in snapshot.quotes]
df=pd.DataFrame(rows)
if not df.empty: st.dataframe(df,width='stretch',hide_index=True)
with st.expander(t('read_help',language)): st.caption(t('read_help_text',language))
st.subheader(t('brief_section',language))
t1,t2,t3=st.tabs([t('tab_full',language),t('tab_vip',language),t('tab_koc',language)])
with t1:
    st.caption(t('cap_full',language)); st.markdown(bundle.full_brief); st.download_button(t('download_brief',language),bundle.full_brief,key='download_brief',file_name='daily_market_brief.md',mime='text/markdown')
with t2:
    st.caption(t('cap_vip',language)); st.code(bundle.vip_message,language=None); st.download_button(t('download_vip',language),bundle.vip_message,key='download_vip',file_name='vip_message.txt',mime='text/plain')
with t3:
    st.caption(t('cap_koc',language)); st.code(bundle.koc_post,language=None); st.download_button(t('download_koc',language),bundle.koc_post,key='download_koc',file_name='koc_post.txt',mime='text/plain')
left,right=st.columns(2)
with left:
    st.subheader(t('chart_performance',language))
    if not df.empty:
        chart=pd.DataFrame([{'Symbol':q.symbol,t('chart_change',language):q.price_change_pct,t('chart_annual',language):q.annualized_funding_pct} for q in snapshot.quotes]).melt(id_vars='Symbol',var_name=t('chart_metric',language),value_name=t('percent',language)).dropna()
        fig=px.bar(chart,x='Symbol',y=t('percent',language),color=t('chart_metric',language),barmode='group'); fig.update_layout(xaxis_title=t('chart_x',language),legend_title_text=''); st.plotly_chart(fig,width='stretch')
with right:
    st.subheader(t('candles',language))
    if snapshot.quotes:
        symbol=st.selectbox(t('chart_symbol',language),[q.symbol for q in snapshot.quotes],key='chart_symbol'); interval=st.radio(t('interval',language),['1h','4h'],horizontal=True,key='candle_interval')
        q=quotes[symbol]; candles=q.candles_1h if interval=='1h' else q.candles_4h
        if candles:
            cdf=pd.DataFrame([{'time':pd.to_datetime(c.open_time,unit='ms',utc=True),'open':c.open,'high':c.high,'low':c.low,'close':c.close} for c in candles]); fig=go.Figure(go.Candlestick(x=cdf.time,open=cdf.open,high=cdf.high,low=cdf.low,close=cdf.close,name=t('candles',language),hovertext=[f"{t('open',language)}: {c.open}<br>{t('high',language)}: {c.high}<br>{t('low',language)}: {c.low}<br>{t('close',language)}: {c.close}" for c in candles],hoverinfo='x+text')); fig.update_layout(height=360,xaxis_rangeslider_visible=False,margin=dict(l=0,r=0,t=10,b=0)); st.plotly_chart(fig,width='stretch')
        else: st.info(t('candle_empty',language))
news_col,alert_col=st.columns(2)
with news_col:
    st.subheader(t('news',language))
    if snapshot.news:
        for n in snapshot.news: st.markdown(f"- [{n.title}]({n.link}) · {t('offline_demo',language) if n.source == 'Offline demo' else n.source} · {news_time(n.published_at)}")
    else: st.caption(t('news_empty',language))
with alert_col:
    st.subheader(t('alerts',language))
    if a.alerts:
        for alert in a.alerts: st.warning(f"{alert.symbol} · {t('alert_'+alert.type,language)}: {alert_display_message(alert,language)}")
    else: st.success(t('no_alerts',language))
st.download_button(t('csv',language),df.to_csv(index=False),key='download_csv',file_name='market_snapshot.csv',mime='text/csv',disabled=df.empty)
st.caption(t('footer',language))
