# Crypto AI Market Brief

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/)

**Live Demo:** [https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/](https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/)

Business development and client relationship teams often need a concise, consistent way to turn fast-moving crypto market data into useful client conversations. Crypto AI Market Brief brings a watchlist snapshot, transparent threshold alerts, and a grounded daily brief into one dashboard for BD teams and crypto market watchers.

Built by **Ming-Hong Wei (魏名宏)** for FinTech and Web3 Business Development, Growth, and Client Relationship roles. GitHub: [minghong777](https://github.com/minghong777).

## Verified features

- Batched Binance spot 24-hour watchlist query, 1h/4h candles, and USD-M futures funding and mark/index data.
- Ordered spot host fallback, bounded transient retries, graceful futures degradation, and a bundled offline demo snapshot.
- Breadth, top movers, quote volume, volatility range, and configurable bilingual threshold alerts.
- English and Traditional Chinese four-section brief, with a built-in data-grounded preview when no compatible LLM key is configured.
- Built-in BD talking points use the actual leading mover, market breadth, funding sentiment, and active alert count to suggest professional, non-forecast conversation openers.
- Streamlit dashboard with KPI cards, interactive market table, Plotly charts, Markdown/CSV downloads, and configurable watchlist and alert thresholds.
- CLI brief generation and offline pytest coverage.

The bundled snapshot is based on a real Binance public API capture from 2026-12-19 at approximately 13:42 Taipei time. BNB and LINK funding values are plausible estimates because those two symbols were missing from the captured futures response. Snapshot data is historical, not current.

## Architecture

```mermaid
flowchart LR
  Binance[Binance Spot and Futures APIs] --> Client[src/binance_client.py]
  Snapshot[src/sample_data.py] --> Client
  Client --> Analytics[src/analytics.py]
  Analytics --> Brief[src/ai_brief.py]
  Client --> Dashboard[app.py Streamlit UI]
  Brief --> Dashboard
  Client --> CLI[cli.py]
  Brief --> CLI
```

`binance_client` normalizes API and snapshot responses into typed dataclasses. `analytics` derives summaries and alerts. `ai_brief` handles compatible LLM synthesis and the offline structured preview. The dashboard and CLI are separate presentation layers.

## Local quick start

Python 3.11 or 3.12 is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Select **Demo Mode** in the sidebar to run without live Binance access. Otherwise the app requests live Binance spot, candle, and futures data; if spot access fails, it shows the bundled snapshot with a concise fallback note. Futures and candle failures degrade those fields while retaining available spot data. The bundled snapshot is historical and is not presented as current market data.

## CLI

```bash
python cli.py --demo --lang en
python cli.py --demo --lang zh --output brief-zh.md
python cli.py --lang en --symbols BTCUSDT ETHUSDT
```

The CLI prints Markdown to stdout and returns a nonzero status only if brief generation or output writing fails.

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `OPENAI_API_KEY` | Optional OpenAI-compatible API key | No key; built-in preview |
| `OPENAI_BASE_URL` | Optional compatible API endpoint (for example, OpenRouter or xAI) | SDK default |
| `OPENAI_MODEL` | Model name for brief synthesis | `gpt-4o-mini` |

Dashboard values can also be entered in the sidebar. The key is used for the request and is not persisted or included in output.

## Tests

Run the offline suite with:

```bash
python -m pytest -q
```

Tests mock HTTP and model responses; they do not require network access or API credentials. GitHub Actions runs the suite on Python 3.11 and 3.12.

## Streamlit Community Cloud deployment

**Live Demo:** [https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/](https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/)

The dashboard is deployed on Streamlit Community Cloud. Open the live demo to explore the watchlist snapshot, threshold alerts, and daily brief without a local install.

1. Push this repository to GitHub and sign in to Streamlit Community Cloud.
2. Create an app from the repository, select `app.py` as the entry point, and deploy.
3. Optionally add `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL` in the app's **Settings → Secrets** as TOML entries (for example, `OPENAI_API_KEY = "..."`). The dashboard reads these values from `st.secrets` when the matching sidebar input is empty; it also works without secrets and uses the built-in preview.

## Disclaimer

Market data and generated briefs are for informational and demonstration purposes only. They are not investment, legal, or financial advice. Historical snapshot values may be stale; verify live information independently before making decisions.
