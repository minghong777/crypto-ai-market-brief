"""Binance spot and USD-M futures market data with a bundled offline snapshot."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Mapping, Sequence

import requests

from .sample_data import SNAPSHOT

DEFAULT_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "AVAXUSDT", "LINKUSDT")
DEFAULT_BASE_URLS = ("https://data-api.binance.vision", "https://api.binance.com")


@dataclass(frozen=True)
class Candle:
    open_time: int
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class MarketQuote:
    symbol: str
    price: float
    price_change_pct: float
    quote_volume: float
    high: float
    low: float
    funding_rate_pct: float | None
    mark_price: float | None
    index_price: float | None
    candles_1h: tuple[Candle, ...]
    candles_4h: tuple[Candle, ...]


@dataclass(frozen=True)
class MarketSnapshot:
    quotes: tuple[MarketQuote, ...]
    is_demo: bool
    source: str
    fetched_at: str
    fallback_reason: str | None = None


class BinanceClient:
    def __init__(self, base_urls: Sequence[str] = DEFAULT_BASE_URLS, timeout: float = 8.0,
                 attempts: int = 3, backoff: float = 0.25, session: Any = None):
        self.base_urls = tuple(base_urls)
        self.timeout = timeout
        self.attempts = max(1, attempts)
        self.backoff = backoff
        self.session = session or requests.Session()

    def _get(self, url: str, params: Mapping[str, Any] | None = None) -> Any:
        last: Exception | None = None
        for attempt in range(self.attempts):
            try:
                response = self.session.get(url, params=params, timeout=self.timeout)
                if response.status_code in (403, 418, 451):
                    response.raise_for_status()
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()
                response.raise_for_status()
                return response.json()
            except (requests.Timeout, requests.ConnectionError) as exc:
                last = exc
            except requests.HTTPError as exc:
                last = exc
                status = getattr(exc.response, "status_code", None)
                if status in (403, 418, 451) or (status is not None and status < 500 and status != 429):
                    raise
            if attempt + 1 < self.attempts:
                time.sleep(self.backoff * (2 ** attempt))
        if last:
            raise last
        raise RuntimeError("Request failed")

    @staticmethod
    def _candles(raw: Sequence[Sequence[Any]]) -> tuple[Candle, ...]:
        return tuple(Candle(int(row[0]), float(row[1]), float(row[2]), float(row[3]), float(row[4]), float(row[5])) for row in raw)

    @classmethod
    def _normalize(cls, spot: Sequence[Mapping[str, Any]], funding: Mapping[str, Mapping[str, Any]],
                   candles: Mapping[str, Mapping[str, Sequence[Any]]], symbols: Sequence[str],
                   is_demo: bool, source: str, reason: str | None = None) -> MarketSnapshot:
        by_symbol = {str(row["symbol"]): row for row in spot}
        quotes = []
        for symbol in symbols:
            row = by_symbol.get(symbol)
            if not row:
                continue
            f = funding.get(symbol)
            quotes.append(MarketQuote(symbol, float(row["lastPrice"]), float(row["priceChangePercent"]),
                float(row["quoteVolume"]), float(row["highPrice"]), float(row["lowPrice"]),
                float(f["lastFundingRate"]) * 100 if f else None,
                float(f["markPrice"]) if f else None, float(f["indexPrice"]) if f else None,
                cls._candles(candles.get("1h", {}).get(symbol, ())), cls._candles(candles.get("4h", {}).get(symbol, ()))))
        return MarketSnapshot(tuple(quotes), is_demo, source, datetime.now(timezone.utc).isoformat(), reason)

    def _demo(self, symbols: Sequence[str], reason: str | None = None) -> MarketSnapshot:
        funding = {str(row["symbol"]): row for row in SNAPSHOT["funding"]}
        candles = {interval: SNAPSHOT[f"klines_{interval}"] for interval in ("1h", "4h")}
        result = self._normalize(SNAPSHOT["spot"], funding, candles, symbols, True, "Bundled demo snapshot", reason)
        # Capture timestamp is 2026-12-19 13:42 Taipei (05:42 UTC).
        return replace(result, fetched_at="2026-12-19T05:42:00+00:00")

    def fetch(self, symbols: Sequence[str] = DEFAULT_SYMBOLS, force_demo: bool = False) -> MarketSnapshot:
        symbols = tuple(symbols)
        if force_demo:
            return self._demo(symbols)
        errors: list[str] = []
        spot = None
        spot_errors: list[str] = []
        for base in self.base_urls:
            try:
                spot = self._get(base.rstrip("/") + "/api/v3/ticker/24hr", {"symbols": json.dumps(list(symbols), separators=(",", ":"))})
                break
            except Exception as exc:
                spot_errors.append(f"spot {base}: {exc}")
        if spot is None:
            return self._demo(symbols, "; ".join(spot_errors) or "Spot endpoint unavailable")
        funding: dict[str, Mapping[str, Any]] = {}
        try:
            all_funding = self._get("https://fapi.binance.com/fapi/v1/premiumIndex")
            if isinstance(all_funding, list):
                funding = {str(item["symbol"]): item for item in all_funding if item.get("symbol") in symbols}
            else:
                raise ValueError("Unexpected funding response")
        except Exception as exc:
            errors.append(f"futures unavailable: {exc}")
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status not in (403, 418, 429, 451):
                for symbol in symbols:
                    try:
                        item = self._get("https://fapi.binance.com/fapi/v1/premiumIndex", {"symbol": symbol})
                        if isinstance(item, dict) and item.get("symbol"):
                            funding[symbol] = item
                    except requests.HTTPError as fallback_exc:
                        errors.append(f"futures {symbol}: {fallback_exc}")
                        if getattr(getattr(fallback_exc, "response", None), "status_code", None) in (418, 429):
                            break
                    except Exception as fallback_exc:
                        errors.append(f"futures {symbol}: {fallback_exc}")
        candle_data: dict[str, dict[str, Sequence[Any]]] = {"1h": {}, "4h": {}}
        def load_candles(symbol: str, interval: str) -> tuple[str, str, Sequence[Any] | None, str | None]:
            for base in self.base_urls:
                try:
                    return symbol, interval, self._get(base.rstrip("/") + "/api/v3/klines", {"symbol": symbol, "interval": interval, "limit": 48}), None
                except Exception as exc:
                    error = str(exc)
            return symbol, interval, None, error if self.base_urls else "No Binance base URLs configured"
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(symbols) * 2))) as pool:
            futures = [pool.submit(load_candles, symbol, interval) for symbol in symbols for interval in ("1h", "4h")]
            for future in as_completed(futures):
                symbol, interval, data, error = future.result()
                if data is not None:
                    candle_data[interval][symbol] = data
                elif error:
                    errors.append(f"{symbol} {interval}: {error}")
        return self._normalize(spot, funding, candle_data, symbols, False, "Live Binance API", "; ".join(errors) if errors else None)


def fetch_market_data(symbols: Sequence[str] = DEFAULT_SYMBOLS, force_demo: bool = False, **kwargs: Any) -> MarketSnapshot:
    return BinanceClient(**kwargs).fetch(symbols, force_demo)
