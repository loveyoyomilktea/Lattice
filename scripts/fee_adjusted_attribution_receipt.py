#!/usr/bin/env python3
"""Emit a deterministic local fee-adjusted attribution receipt."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from scripts.fee_adjusted_attribution import build_receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path, help="JSON file containing an array of observations")
    parser.add_argument("output", type=Path, help="receipt JSON destination")
    args = parser.parse_args()
    samples = json.loads(args.input.read_text())
    if not isinstance(samples, list):
        raise ValueError("input must contain a JSON array")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(build_receipt(samples), indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
