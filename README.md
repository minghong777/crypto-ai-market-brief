# Crypto AI Market Brief v2

[![Streamlit App](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/)

**Live Demo:** [https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/](https://crypto-ai-market-brief-3lurfwjr7hdtg6kymbw4bt.streamlit.app/)

A bilingual daily crypto trading and Web3 business development dashboard and CLI. The Streamlit sidebar's **語言 / Language** selector switches the complete dashboard interface, including controls, metrics, tables, charts, alerts, and downloads, between English and Traditional Chinese. It combines public spot and derivatives data with deterministic analytics and ready-to-send client copy.

## Data and resilience

The client tries Binance Spot and USD-M Futures first. When Binance is restricted (including HTTP 403/451), times out, returns no watchlist data, or omits required mark/index/funding fields, it falls back to OKX public Spot and derivatives endpoints. OKX per-symbol funding, open interest, mark/index, account ratio, and candles are fetched concurrently. Only when both providers fail does it use the bundled offline snapshot. Provider and live/offline state are explicit. No API key is needed for market data.

The pipeline includes funding annualization, mark/index basis, USD open interest, long/short account ratio, Alternative.me Fear & Greed and parallel RSS headlines from Cointelegraph, Decrypt, and CryptoSlate. Sentiment and news failures are non-fatal. Threshold alerts and gainers/decliners/movers use deterministic calculations. Rule-based English and Traditional Chinese full briefs, VIP messages, and KOC posts work without an LLM; an optional OpenAI-compatible key can be used by integrations.

## Run

```bash
streamlit run app.py
python cli.py --demo --lang en
python cli.py --demo --lang zh --output brief-zh.md
python cli.py --lang en --symbols BTCUSDT ETHUSDT
```

`--demo` always uses the packaged historical snapshot. The default CLI and dashboard try live providers before snapshot fallback. Custom symbols accept comma, whitespace, or newline-separated base symbols and USDT pairs.

## Offline tests

```bash
/workspace/crypto_audit/.venv/bin/pytest -v
```

The suite uses mocked HTTP responses, XML fixtures, demo data, and headless Streamlit AppTest runs; it does not require network access or credentials.

## Web3 BD workflows

The full brief covers breadth, movers, funding and annualization, basis, open interest, account positioning, crowding, sentiment, headlines, and alerts. The VIP message is concise for Telegram or LINE outreach. The KOC draft is formatted as a community recap with a discussion prompt. All three are available in English and Traditional Chinese.

## Configuration

No new dependencies are required. Optional OpenAI-compatible configuration uses `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL`. Market data and generated copy are informational and are not investment advice.
