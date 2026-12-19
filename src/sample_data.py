"""Load the bundled Binance capture; BNB/LINK funding are plausible estimates."""
from __future__ import annotations
import json
from pathlib import Path

SNAPSHOT = json.loads((Path(__file__).parent / "sample_data" / "snapshot.json").read_text(encoding="utf-8"))
