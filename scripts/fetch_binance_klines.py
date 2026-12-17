#!/usr/bin/env python3
"""Fetch free public Binance klines (no API key) for backtests.

Uses the public market-data mirror https://data-api.binance.vision
(no authentication, no account). Data is Binance's; check Binance
terms before redistributing. This script only downloads to a local
cache directory chosen by the operator; the repository ships no
market data.

Usage:
    python scripts/fetch_binance_klines.py --symbol BTCUSDT \
        --interval 1d --limit 1000 --out data-cache/BTCUSDT_1d.json

Pagination: Binance returns at most 1000 klines per request; the
script pages backwards with endTime until --limit bars are collected
or history is exhausted. The still-forming last bar is dropped by
default (--keep-forming to keep it, for inspection only).
"""

import argparse
import json
import pathlib
import sys
import time
import urllib.request

BASE = "https://data-api.binance.vision/api/v3/klines"


def fetch_page(symbol, interval, limit, end_time=None):
    url = f"{BASE}?symbol={symbol}&interval={interval}&limit={limit}"
    if end_time is not None:
        url += f"&endTime={end_time}"
    request = urllib.request.Request(
        url, headers={"User-Agent": "bshl-backtest-fetch/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_klines(symbol, interval, limit, pause=0.25):
    rows = []
    end_time = None
    while len(rows) < limit:
        page = fetch_page(symbol, interval, min(1000, limit - len(rows)),
                          end_time)
        if not page:
            break
        rows = page + rows
        end_time = page[0][0] - 1
        if len(page) < 2:
            break
        time.sleep(pause)  # stay far below public rate limits
    # De-duplicate by open time, oldest first.
    seen = {}
    for row in rows:
        seen[row[0]] = row
    return [seen[key] for key in sorted(seen)][-limit:]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="1d")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--out", required=True)
    parser.add_argument("--keep-forming", action="store_true",
                        help="keep the still-forming last bar")
    args = parser.parse_args(argv)
    rows = fetch_klines(args.symbol, args.interval, args.limit)
    if not args.keep_forming and rows:
        rows = rows[:-1]  # last bar is still forming; closed bars only
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows), encoding="utf-8")
    print(f"{args.symbol} {args.interval}: {len(rows)} closed bars "
          f"-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
