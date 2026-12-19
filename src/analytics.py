"""Deterministic market summary and threshold-based anomaly detection."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Sequence
from .binance_client import MarketQuote, MarketSnapshot

@dataclass(frozen=True)
class Alert:
    symbol: str
    type: str
    severity: str
    value: float
    threshold: float
    message: dict[str, str]

@dataclass(frozen=True)
class MarketAnalytics:
    gainers: int
    losers: int
    unchanged: int
    total_quote_volume: float
    average_funding_rate_pct: float | None
    top_gainers: tuple[MarketQuote, ...]
    top_losers: tuple[MarketQuote, ...]
    alerts: tuple[Alert, ...]

def volatility_range_pct(quote: MarketQuote) -> float:
    return (quote.high - quote.low) / quote.low * 100 if quote.low > 0 else 0.0

def analyze_market(snapshot: MarketSnapshot, move_threshold: float = 5.0,
                   funding_threshold: float = 0.03, volatility_threshold: float = 8.0) -> MarketAnalytics:
    quotes = snapshot.quotes
    gainers = sum(q.price_change_pct > 0 for q in quotes)
    losers = sum(q.price_change_pct < 0 for q in quotes)
    unchanged = len(quotes) - gainers - losers
    rates = [q.funding_rate_pct for q in quotes if q.funding_rate_pct is not None]
    alerts: list[Alert] = []
    for q in quotes:
        if abs(q.price_change_pct) >= move_threshold:
            alerts.append(Alert(q.symbol, "large_move", "high" if abs(q.price_change_pct) >= move_threshold * 1.5 else "medium", q.price_change_pct, move_threshold,
                {"en": f"24h move is {q.price_change_pct:+.2f}% (threshold {move_threshold:.2f}%).", "zh": f"24 小時漲跌幅為 {q.price_change_pct:+.2f}%（門檻 {move_threshold:.2f}%）。"}))
        if q.funding_rate_pct is not None and abs(q.funding_rate_pct) >= funding_threshold:
            alerts.append(Alert(q.symbol, "extreme_funding", "high" if abs(q.funding_rate_pct) >= funding_threshold * 2 else "medium", q.funding_rate_pct, funding_threshold,
                {"en": f"Funding rate is {q.funding_rate_pct:+.4f}% (threshold ±{funding_threshold:.4f}%).", "zh": f"資金費率為 {q.funding_rate_pct:+.4f}%（門檻 ±{funding_threshold:.4f}%）。"}))
        volatility = volatility_range_pct(q)
        if volatility >= volatility_threshold:
            alerts.append(Alert(q.symbol, "high_volatility", "high" if volatility >= volatility_threshold * 1.5 else "medium", volatility, volatility_threshold,
                {"en": f"24h high-low range is {volatility:.2f}% (threshold {volatility_threshold:.2f}%).", "zh": f"24 小時高低區間為 {volatility:.2f}%（門檻 {volatility_threshold:.2f}%）。"}))
    return MarketAnalytics(gainers, losers, unchanged, sum(q.quote_volume for q in quotes), sum(rates) / len(rates) if rates else None,
        tuple(sorted(quotes, key=lambda q:q.price_change_pct, reverse=True)[:3]), tuple(sorted(quotes, key=lambda q:q.price_change_pct)[:3]), tuple(alerts))
