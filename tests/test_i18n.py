import re
import os
from pathlib import Path
from streamlit.testing.v1 import AppTest
from src.i18n import TRANSLATIONS, t

ROOT=Path(__file__).resolve().parents[1]
CJK_ALLOW={'btc','eth','api_key','base_url','model','interval','custom_placeholder','language','english','chinese','status_live','status_demo','chart_symbol','tab_koc','fear_extreme','fear','greed','greed_extreme','neutral_fng','offline_symbols'}

def test_translation_catalog_is_complete_and_bilingual():
    assert set(TRANSLATIONS['en']) == set(TRANSLATIONS['zh'])
    assert all(v.strip() for lang in TRANSLATIONS.values() for v in lang.values())
    used=set(re.findall(r"\bt\(['\"]([^'\"]+)", (ROOT/'app.py').read_text()))
    used.discard('alert_')
    assert used <= set(TRANSLATIONS['en'])
    assert all(re.search(r'[\u4e00-\u9fff]',v) for k,v in TRANSLATIONS['zh'].items() if k not in CJK_ALLOW)
    assert all(not re.search(r'[\u4e00-\u9fff]',v) for k,v in TRANSLATIONS['en'].items() if k not in {'language','chinese'})

def test_t_formats():
    assert t('status_live','zh',provider='OKX') == '即時數據 · OKX'

def _run(lang):
    os.environ['CRYPTO_BRIEF_DEMO']='1'
    at=AppTest.from_file(str(ROOT/'app.py'),default_timeout=20).run()
    next(x for x in at.selectbox if x.key=='language_selector').select(lang).run()
    return at

def test_apptest_demo_both_languages():
    for lang in ('English','繁體中文'):
        at=_run(lang)
        assert not at.exception
        assert all(not re.search(r'\b([A-Z0-9]+USDT) · [^\n]*?\1\s*[:：]', warning.value) for warning in at.warning)
        labels=[x.label for group in (at.metric,at.tabs,at.button,at.selectbox,at.multiselect,at.number_input,at.text_input,at.toggle,at.expander,at.radio) for x in group]
        values=[str(x.value) for group in (at.metric,at.warning,at.info,at.success,at.dataframe,at.markdown,at.title,at.subheader,at.caption,at.radio) for x in group if hasattr(x,'value')]
        rendered=' '.join(labels+values)
        if lang=='繁體中文':
            for old in ('Market controls','Watchlist','Quick add','Custom symbols','Alert thresholds','Demo mode','Refresh','Market & Derivatives Overview','Daily Brief & Web3 BD Copy','Full Market Brief','VIP Client Quick Message','KOC / Community Post','Active Risk Alerts','Live Crypto News','Annualized Funding','Fear & Greed','Metric','gainers / losers','vs yesterday','Large move','Offline demo'):
                assert old not in rendered
        else:
            assert not re.search(r'[\u4e00-\u9fff]',rendered.replace('語言 / Language',''))

def test_widget_state_survives_language_switch():
    at=_run('English')
    next(x for x in at.multiselect if x.key=='watchlist').set_value(['BTCUSDT','ETHUSDT']).run()
    next(x for x in at.number_input if x.key=='move_threshold').set_value(2.).run()
    next(x for x in at.selectbox if x.key=='chart_symbol').select('ETHUSDT').run()
    next(x for x in at.selectbox if x.key=='language_selector').select('繁體中文').run()
    assert not at.exception
    assert next(x for x in at.multiselect if x.key=='watchlist').value==['BTCUSDT','ETHUSDT']
    assert next(x for x in at.number_input if x.key=='move_threshold').value==2.
    assert next(x for x in at.selectbox if x.key=='chart_symbol').value=='ETHUSDT'
