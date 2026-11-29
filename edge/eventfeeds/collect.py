"""Run every event feed, append new events to data/events/events.csv and write signals/events.json.

    python run.py events

One feed failing never stops the others. The OFAC list has no dates, so new entries are found by
diffing against data/events/ofac_ids.txt (the first run only records the baseline).
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import config
from edge import store
from edge.eventfeeds import feeds

EVENTS_DIR = config.DATA_DIR / "events"
EVENTS_CSV = EVENTS_DIR / "events.csv"
OFAC_IDS = EVENTS_DIR / "ofac_ids.txt"
SUMMARY_JSON = config.SIGNALS_DIR / "events.json"
SUMMARY_DAYS = 7
SUMMARY_MAX = 250


def _safe(label, fn, default=None):
    try:
        return fn()
    except Exception as exc:
        print(f"events: {label} failed: {type(exc).__name__}: {exc}")
        return default if default is not None else []


def gather(get=feeds.default_get, env=os.environ, sleep=None, ofac_ids: Path = OFAC_IDS, now: datetime | None = None):
    """All fetched events, plus the OFAC id set to persist (or None if OFAC failed)."""
    now = now or datetime.now(timezone.utc)
    rows: list[dict] = []
    rows += _safe("usgs", lambda: feeds.usgs(get))
    rows += _safe("nws", lambda: feeds.nws(get))
    rows += _safe("eonet", lambda: feeds.eonet(get))
    rows += _safe("firms", lambda: feeds.firms(env.get("FIRMS_MAP_KEY"), get))
    rows += _safe("gdelt", lambda: feeds.gdelt(get, **({"sleep": sleep} if sleep else {})))
    rows += _safe("ofsi", lambda: feeds.ofsi(get, today=now))
    seen = set(ofac_ids.read_text().split()) if ofac_ids.exists() else None
    new_ofac, ids = [], None
    try:
        new_ofac, ids = feeds.ofac_new(get, seen, now)
    except Exception as exc:
        print(f"events: ofac failed: {type(exc).__name__}: {exc}")
    return rows + new_ofac, ids


def summarise(path: Path = EVENTS_CSV, now: datetime | None = None, days: int = SUMMARY_DAYS) -> dict:
    now = now or datetime.now(timezone.utc)
    df = store.read_csv(path)
    items: list[dict] = []
    counts: dict[str, int] = {}
    if not df.empty:
        ts = pd.to_datetime(df["ts"], utc=True, errors="coerce")
        recent = df[ts >= now - timedelta(days=days)].assign(_ts=ts).sort_values("_ts", ascending=False)
        counts = {k: int(v) for k, v in recent["source"].value_counts().items()}
        for r in recent.head(SUMMARY_MAX).to_dict("records"):
            r.pop("_ts", None)
            r["tickers"] = [t for t in r["tickers"].split() if t]
            r["zones"] = [z for z in r["zones"].split("; ") if z]
            for k in ("magnitude", "lat", "lon"):
                try:
                    r[k] = float(r[k]) if r[k] != "" else None
                except ValueError:
                    pass  # severity labels such as "Extreme" stay as text
            items.append(r)
    return {"generated_at": now.isoformat(timespec="seconds"), "window_days": days, "counts": counts, "items": items}


def run(get=feeds.default_get, env=os.environ, sleep=None, events_csv: Path = EVENTS_CSV, ofac_ids: Path = OFAC_IDS,
        summary: Path = SUMMARY_JSON, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    rows, ids = gather(get, env, sleep, ofac_ids, now)
    added = store.append_dedupe(events_csv, pd.DataFrame(rows, columns=feeds.COLUMNS), ["id"]) if rows else pd.DataFrame()
    if ids:
        ofac_ids.parent.mkdir(parents=True, exist_ok=True)
        ofac_ids.write_text("\n".join(sorted(ids, key=int)) + "\n")
    out = summarise(events_csv, now)
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text(json.dumps(out, indent=1) + "\n")
    print(f"events: fetched {len(rows)}, {len(added)} new; {len(out['items'])} in the last {out['window_days']} days {out['counts']}")
    return out
