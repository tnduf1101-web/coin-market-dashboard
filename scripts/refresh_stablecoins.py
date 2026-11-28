"""Prepare the public Stablecoin Beat par-supply series for the dashboard."""

from datetime import date, datetime, timezone
import json
import math
from urllib.request import Request, urlopen


HISTORY_URL = "https://stablecoinbeat.com/deep-history.json"


def parse_history(source, today):
    days = source["dates"]
    caps = source["total_market_cap_usd"]
    if len(days) != len(caps) or days != sorted(set(days)):
        raise ValueError("Stablecoin dates and values are misaligned")

    published = datetime.fromisoformat(source["generated"])
    if published.tzinfo is None or published.astimezone(timezone.utc).date() > today:
        raise ValueError("Invalid stablecoin publication timestamp")

    daily = []
    for day, cap in zip(days, caps):
        if date.fromisoformat(day) >= today:
            continue
        if cap is not None and (type(cap) not in (int, float) or not math.isfinite(cap) or cap <= 0):
            raise ValueError(f"Invalid stablecoin market cap on {day}")
        daily.append([day, cap])
    if not any(cap is not None for _, cap in daily):
        raise ValueError("No completed stablecoin observations")

    return {"publishedAt": source["generated"], "daily": daily}


def load_json(url):
    request = Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "Long-Term-Crypto-Dashboard/1.0",
    })
    with urlopen(request, timeout=20) as response:
        return json.load(response)


def refresh(target, site_url=None):
    try:
        snapshot = parse_history(load_json(HISTORY_URL), datetime.now(timezone.utc).date())
    except (OSError, TypeError, ValueError, KeyError) as error:
        print(f"Stablecoin source unavailable: {error}")
        if not site_url:
            return
        try:
            snapshot = load_json(f"{site_url.rstrip('/')}/stablecoin-data.json")
            days, caps = zip(*snapshot["daily"])
            snapshot = parse_history({
                "dates": list(days), "total_market_cap_usd": list(caps),
                "generated": snapshot["publishedAt"],
            }, datetime.now(timezone.utc).date())
        except (OSError, TypeError, ValueError, KeyError) as fallback_error:
            print(f"Previous stablecoin deployment unavailable; keeping local data: {fallback_error}")
            return
        print("Keeping the previously deployed stablecoin observations.")

    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, separators=(",", ":")) + "\n", encoding="utf-8")
    temporary.replace(target)
    print(f"Stablecoin data: {len(snapshot['daily'])} daily observations, published {snapshot['publishedAt']}.")
