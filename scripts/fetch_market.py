#!/usr/bin/env python3
"""Refresh the prototype's public Coin Metrics snapshot without an API key.

Run from the project root: python scripts/fetch_market.py
No packages are required. A failed refresh leaves market-data.json unchanged.
Daily observations retain their source UTC date; incomplete UTC days, ISO weeks
(Monday through Sunday), and calendar months are never used as closed candles.
"""

from __future__ import annotations

import argparse
from collections import deque
from datetime import date, datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen


API_URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
ASSETS = {
    "btc": {"label": "Bitcoin", "start": "2013-01-01",
            "metrics": ["PriceUSD", "CapMVRVCur", "HashRate", "IssTotUSD"]},
    "eth": {"label": "Ethereum", "start": "2015-01-01", "metrics": ["PriceUSD"]},
}


def number(value):
    """Reject missing, non-numeric and non-finite upstream values."""
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def sma(values, period):
    result = []
    window = deque()
    total = 0.0
    for value in values:
        if value is None:
            window.clear()
            total = 0.0
            result.append(None)
            continue
        window.append(value)
        total += value
        if len(window) > period:
            total -= window.popleft()
        result.append(total / period if len(window) == period else None)
    return result


def ema(values, period):
    """SMA seed after a full contiguous window, then standard EMA smoothing."""
    result = []
    seed = []
    previous = None
    alpha = 2.0 / (period + 1)
    for value in values:
        if value is None:
            seed = []
            previous = None
        elif previous is not None:
            previous = value * alpha + previous * (1 - alpha)
        else:
            seed.append(value)
            if len(seed) == period:
                previous = sum(seed) / period
        result.append(previous)
    return result


def rsi(values, period=14):
    """Wilder RSI: 14 price changes seed the initial average gains/losses."""
    result = []
    previous = None
    gains = []
    losses = []
    average_gain = average_loss = None
    for value in values:
        current = None
        if value is None:
            previous = None
            gains = []
            losses = []
            average_gain = average_loss = None
        elif previous is None:
            previous = value
        else:
            change = value - previous
            gain, loss = max(change, 0.0), max(-change, 0.0)
            previous = value
            if average_gain is None:
                gains.append(gain)
                losses.append(loss)
                if len(gains) == period:
                    average_gain, average_loss = sum(gains) / period, sum(losses) / period
            else:
                average_gain = (average_gain * (period - 1) + gain) / period
                average_loss = (average_loss * (period - 1) + loss) / period
            if average_gain is not None:
                if average_loss == 0:
                    current = 50.0 if average_gain == 0 else 100.0
                else:
                    current = 100 - 100 / (1 + average_gain / average_loss)
        result.append(current)
    return result


def macd(values):
    fast, slow = ema(values, 12), ema(values, 26)
    line = [a - b if a is not None and b is not None else None for a, b in zip(fast, slow)]
    return line, ema(line, 9)


def add_indicators(rows):
    prices = [row["price"] for row in rows]
    strength = rsi(prices)
    line, signal = macd(prices)
    for index, row in enumerate(rows):
        row.update(rsi=strength[index], macd=line[index], signal=signal[index])
    return rows


def completed_periods(daily, period, as_of):
    """Sample actual final UTC dates; never promote an incomplete period."""
    result = []
    for row in daily:
        day = date.fromisoformat(row["date"])
        if day >= as_of:
            continue
        is_close = day.weekday() == 6 if period == "weekly" else (day + timedelta(days=1)).month != day.month
        if is_close:
            # Keep missing close prices null, so indicator windows reset rather
            # than treating another day as that week's/month's close.
            result.append(dict(row))
    return add_indicators(result)


def latest(rows, key):
    return next((row for row in reversed(rows) if row.get(key) is not None), None)


def build_asset(asset, raw, as_of):
    source = {}
    for row in raw:
        day = date.fromisoformat(row["time"][:10])
        if day < as_of:
            source[day] = row
    if not source:
        raise ValueError(f"No completed daily observations returned for {asset}")

    first, last = min(source), max(source)
    dates = [first + timedelta(days=index) for index in range((last - first).days + 1)]
    prices = [number(source.get(day, {}).get("PriceUSD")) for day in dates]
    # Zero/negative prices are not meaningful market observations.
    prices = [value if value is not None and value > 0 else None for value in prices]
    mvrv = [number(source.get(day, {}).get("CapMVRVCur")) if asset == "btc" else None for day in dates]
    mvrv = [value if value is not None and value > 0 else None for value in mvrv]
    hashes = [number(source.get(day, {}).get("HashRate")) if asset == "btc" else None for day in dates]
    issuance = [number(source.get(day, {}).get("IssTotUSD")) if asset == "btc" else None for day in dates]
    hashes = [value if value is not None and value > 0 else None for value in hashes]
    issuance = [value if value is not None and value >= 0 else None for value in issuance]
    average = sma(prices, 200)
    hash30, hash60 = sma(hashes, 30), sma(hashes, 60)
    issuance365 = sma(issuance, 365)
    daily = []
    for index, day in enumerate(dates):
        price, valuation = prices[index], mvrv[index]
        daily.append({
            "date": day.isoformat(), "price": price, "sma200": average[index],
            "mvrv": valuation,
            "realizedPrice": price / valuation if price is not None and valuation is not None else None,
            "nupl": 1 - 1 / valuation if valuation is not None else None,
            "hash30": hash30[index], "hash60": hash60[index],
            "puell": issuance[index] / issuance365[index]
            if issuance[index] is not None and issuance365[index] is not None and issuance365[index] > 0 else None,
        })
    add_indicators(daily)
    weekly = completed_periods(daily, "weekly", as_of)
    monthly = completed_periods(daily, "monthly", as_of)
    price_row = latest(daily, "price")
    if price_row is None:
        raise ValueError(f"No valid positive prices returned for {asset}")
    valuation_row = latest(daily, "mvrv")
    weekly_rsi_row = latest(weekly, "rsi")
    hash_rows = [row for row in daily if row["hash30"] is not None and row["hash60"] is not None]
    hash_row = hash_rows[-1] if hash_rows else None
    hash_state = None
    if hash_row is not None:
        hash_state = "stress" if hash_row["hash30"] < hash_row["hash60"] else "healthy"
        if hash_state == "healthy" and len(hash_rows) > 1:
            previous_hash = hash_rows[-2]
            consecutive = (date.fromisoformat(hash_row["date"]) -
                           date.fromisoformat(previous_hash["date"])).days == 1
            if consecutive and previous_hash["hash30"] < previous_hash["hash60"]:
                hash_state = "recovery"
    ath = max(value for value in prices if value is not None)
    summary = {
        "date": price_row["date"], "price": price_row["price"],
        "rsiWeekly": weekly_rsi_row["rsi"] if weekly_rsi_row else None,
        "rsiWeeklyDate": weekly_rsi_row["date"] if weekly_rsi_row else None,
        "mvrv": valuation_row["mvrv"] if valuation_row else None,
        "mvrvDate": valuation_row["date"] if valuation_row else None,
        "hashState": hash_state, "hashDate": hash_row["date"] if hash_row else None,
        "drawdown": price_row["price"] / ath - 1,
        "ath": ath,
    }
    return {"label": ASSETS[asset]["label"], "daily": daily, "weekly": weekly,
            "monthly": monthly, "summary": summary}


def request_url(asset, as_of):
    return API_URL + "?" + urlencode({
        "assets": asset, "metrics": ",".join(ASSETS[asset]["metrics"]),
        "frequency": "1d", "start_time": ASSETS[asset]["start"],
        "end_time": (as_of - timedelta(days=1)).isoformat() + "T23:59:59Z",
        "page_size": 10000,
    })


def fetch_asset(asset, as_of, *, timeout=45, attempts=3):
    url = request_url(asset, as_of)
    rows = []
    visited = set()
    while url:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "community-api.coinmetrics.io" or url in visited:
            raise ValueError("Unexpected pagination URL from Coin Metrics")
        visited.add(url)
        request = Request(url, headers={"Accept": "application/json", "User-Agent": "Longview-Prototype/1.0"})
        for attempt in range(attempts):
            try:
                with urlopen(request, timeout=timeout) as response:
                    payload = json.load(response)
                break
            except (URLError, TimeoutError) as error:
                if isinstance(error, HTTPError) and error.code not in (429, 500, 502, 503, 504):
                    raise
                if attempt == attempts - 1:
                    raise
                time.sleep(attempt + 1)
        if not isinstance(payload.get("data"), list):
            raise ValueError("Coin Metrics response has no data array")
        rows.extend(payload["data"])
        url = payload.get("next_page_url")
    return rows


def build_snapshot(now=None, *, timeout=45, attempts=3):
    now = now or datetime.now(timezone.utc)
    now = now.astimezone(timezone.utc)
    as_of = now.date()
    generated_at = now.isoformat(timespec="seconds").replace("+00:00", "Z")
    assets = {}
    for asset in ASSETS:
        rows = fetch_asset(asset, as_of, timeout=timeout, attempts=attempts)
        assets[asset] = build_asset(asset, rows, as_of)
    return {
        "generatedAt": generated_at,
        "asOfDate": as_of.isoformat(),
        "assets": assets,
        "sources": [{
            "id": "coinmetrics-community", "name": "Coin Metrics Community Data",
            "url": "https://coinmetrics.io/community-network-data/",
            "apiUrl": API_URL,
            "queryUrls": {asset: request_url(asset, as_of) for asset in ASSETS},
            "license": "CC BY-NC 4.0", "licenseUrl": "https://creativecommons.org/licenses/by-nc/4.0/",
            "retrievedAt": generated_at, "frequency": "1d",
            "metrics": {asset: ASSETS[asset]["metrics"] for asset in ASSETS},
            "notes": "Public keyless community API; noncommercial prototype. Availability differs by metric; null means missing or warming up.",
        }],
        "methodology": {
            "time": "UTC. Daily data excludes the current UTC date. Weeks close Sunday and months close on their last date. Partial periods are excluded.",
            "sma200": "200 completed daily observations; sampled at weekly/monthly closes without changing the 200-day window.",
            "rsi": "Wilder RSI(14), calculated separately from each timeframe's completed closing prices. Flat windows return 50.",
            "macd": "EMA(12) minus EMA(26), signal EMA(9); EMAs use a full-window SMA seed. Missing prices reset indicator warmup.",
            "mvrv": "Coin Metrics CapMVRVCur, BTC only. Derived realized price = PriceUSD / MVRV; derived NUPL = 1 - 1 / MVRV. These are algebraic derivatives, not independent sources.",
            "hash": "BTC HashRate simple moving averages over 30 and 60 days. stress: 30 < 60; recovery: crossing from 30 < 60 to 30 >= 60 on consecutive UTC dates with valid averages; healthy: 30 >= 60 otherwise. A gap in valid averages cannot establish a recovery crossing.",
            "puell": "BTC total issuance USD (IssTotUSD) / its trailing 365-day simple average, matching Coin Metrics PuellMulTot. IssTotUSD covers newly issued units and excludes transaction fees.",
            "drawdown": "Latest completed daily price / maximum observed daily price since the asset's source history starts, minus 1. This is a daily-close drawdown, not an intraday ATH drawdown.",
            "missing": "No forward filling. Per-metric summary dates reflect each metric's latest actual observation. ETH valuation and mining fields are unavailable in this prototype.",
        },
    }
def refresh(target, now=None):
    payload = build_snapshot(now)
    # Build the complete snapshot first and replace atomically, preserving the
    # existing usable cache when either upstream fetch or serialization fails.
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=target.name + ".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(payload, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            handle.write("\n")
        os.replace(temporary, target)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "market-data.json")
    parser.add_argument("--as-of", type=date.fromisoformat, help="Exclude this UTC date and later; cannot be in the future")
    arguments = parser.parse_args()
    now = datetime.now(timezone.utc)
    if arguments.as_of:
        if arguments.as_of > now.date():
            parser.error("--as-of cannot be in the future")
        now = datetime.combine(arguments.as_of, now.timetz())
    try:
        payload = refresh(arguments.output, now)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Refresh failed; existing cache preserved: {error}", file=sys.stderr)
        return 1
    for asset, data in payload["assets"].items():
        summary = data["summary"]
        print(f"{asset.upper()}: {len(data['daily'])} daily, {len(data['weekly'])} weekly, "
              f"{len(data['monthly'])} monthly; latest price {summary['date']}; "
              f"MVRV {summary['mvrvDate'] or 'unavailable'}; hash {summary['hashDate'] or 'unavailable'}")
    print(f"Saved {arguments.output} at {payload['generatedAt']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
