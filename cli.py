"""Command line entry point for the daily market brief."""
from __future__ import annotations
import argparse
from pathlib import Path
import sys
from src.binance_client import DEFAULT_SYMBOLS, fetch_market_data
from src.ai_brief import generate_brief

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a crypto market daily brief")
    parser.add_argument("--lang", choices=("zh", "en"), default="en")
    parser.add_argument("--demo", action="store_true", help="Use bundled offline snapshot")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--symbols", nargs="+", default=list(DEFAULT_SYMBOLS))
    args = parser.parse_args(argv)
    try:
        snapshot = fetch_market_data(args.symbols, force_demo=args.demo)
        brief = generate_brief(snapshot, args.lang)
        print(brief)
        if args.output:
            args.output.write_text(brief + "\n", encoding="utf-8")
        return 0
    except Exception as exc:
        print(f"Unable to generate market brief: {exc}", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
