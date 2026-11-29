"""Fetchers for the event feeds. Every function takes `get(url, headers=None)` so tests run offline.

Each returns a list of event dicts with the columns in COLUMNS:
  id, source, kind, ts (UTC ISO), title, magnitude, lat, lon, region, url, tickers (space separated), zones
"""
import csv
import hashlib
import io
import math
import re
import time
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

from edge import http
from edge.eventfeeds import exposure

COLUMNS = ["id", "source", "kind", "ts", "title", "magnitude", "lat", "lon", "region", "url", "tickers", "zones"]
UA = "trading-signals-research (+https://github.com/armaanf-dot/trading-signals)"

USGS_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
NWS_URL = "https://api.weather.gov/alerts/active?severity=Extreme,Severe"
EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events?status=open&category=wildfires,severeStorms&limit=200"
FIRMS_URL = "https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/VIIRS_NOAA20_NRT/{west},{south},{east},{north}/1"
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
OFAC_URL = "https://www.treasury.gov/ofac/downloads/sdn.csv"
OFSI_URL = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml"

QUAKE_MIN_MAG = 5.5          # anywhere; smaller (>= 4.5) only if inside an exposure zone
EONET_MAX_AGE_DAYS = 3
FIRMS_MIN_DETECTIONS = 20    # in one zone box before it is worth reporting
SANCTIONS_RECENT_DAYS = 30

GDELT_QUERIES = [
    ("sanctions", '(sanctions OR embargo OR "asset freeze")'),
    ("supply", '("port strike" OR "refinery fire" OR "factory fire" OR "pipeline explosion" OR "mine collapse" OR "plant explosion")'),
    ("cyber", '("cyberattack" OR "ransomware attack" OR "data breach")'),
    ("trade", '(tariffs OR "export ban" OR "export controls" OR "trade war")'),
]


def default_get(url: str, headers: dict | None = None):
    return http.get(url, headers={"User-Agent": UA, **(headers or {})})


def _iso(ms: float) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat(timespec="seconds")


def _row(**kw) -> dict:
    row = {c: "" for c in COLUMNS}
    row.update({k: ("" if v is None else v) for k, v in kw.items()})
    if isinstance(row["tickers"], list):
        row["tickers"] = " ".join(row["tickers"])
    if isinstance(row["zones"], list):
        row["zones"] = "; ".join(row["zones"])
    return row


# ---------------------------------------------------------------- earthquakes
def usgs(get=default_get) -> list[dict]:
    out = []
    for f in get(USGS_URL).json().get("features", []):
        p, g = f["properties"], f["geometry"]["coordinates"]
        mag, lon, lat = p.get("mag"), g[0], g[1]
        if mag is None:
            continue
        tickers, zones = exposure.tickers_for_point(exposure.QUAKE, lat, lon)
        if mag < QUAKE_MIN_MAG and not zones:
            continue
        out.append(_row(id=f"usgs:{f['id']}", source="usgs", kind="quake", ts=_iso(p["time"]), title=p.get("title") or p.get("place"),
                        magnitude=mag, lat=lat, lon=lon, region=p.get("place"), url=p.get("url"), tickers=tickers, zones=zones))
    return out


# ---------------------------------------------------------------- severe weather (US)
def nws(get=default_get) -> list[dict]:
    out = []
    for f in get(NWS_URL).json().get("features", []):
        p = f["properties"]
        if p.get("status") != "Actual" or p.get("messageType") == "Cancel":
            continue
        states = {z[:2] for z in (p.get("geocode") or {}).get("UGC", []) if len(z) >= 2}
        tickers, zones = exposure.tickers_for_nws(p.get("event", ""), states)
        if not tickers and p.get("severity") != "Extreme":
            continue
        out.append(_row(id=f"nws:{p['id']}", source="nws", kind="storm", ts=(p.get("sent") or p.get("effective") or "")[:25],
                        title=p.get("headline") or p.get("event"), magnitude=p.get("severity"), region=p.get("areaDesc", "")[:160],
                        url=p.get("@id") or f.get("id"), tickers=tickers, zones=zones))
    return out


# ---------------------------------------------------------------- fires and storms worldwide (NASA EONET)
def eonet(get=default_get, now: datetime | None = None, max_age_days: int = EONET_MAX_AGE_DAYS) -> list[dict]:
    """Open EONET wildfires and storms. Old, long-burning fires are kept only if they sit in an exposure zone."""
    now = now or datetime.now(timezone.utc)
    out = []
    for e in get(EONET_URL).json().get("events", []):
        if not e.get("geometry"):
            continue
        last = e["geometry"][-1]
        if last.get("type") != "Point":
            continue
        lon, lat = last["coordinates"][:2]
        cat = (e.get("categories") or [{}])[0].get("id", "")
        kind = exposure.FIRE if cat == "wildfires" else exposure.STORM
        tickers, zones = exposure.tickers_for_point(kind, lat, lon)
        mag = last.get("magnitudeValue")
        try:
            age = (now - datetime.fromisoformat(last["date"].replace("Z", "+00:00"))).days
        except (KeyError, ValueError):
            age = 0
        if age > max_age_days and not zones:
            continue
        out.append(_row(id=f"eonet:{e['id']}", source="eonet", kind=kind, ts=last.get("date", ""), title=e.get("title"),
                        magnitude=f"{mag} {last.get('magnitudeUnit', '')}".strip() if mag is not None else "",
                        lat=lat, lon=lon, region=e.get("description") or "", url=e.get("link"), tickers=tickers, zones=zones))
    return out


# ---------------------------------------------------------------- satellite fire detections (needs a free MAP_KEY)
def firms(key: str | None, get=default_get, today: str | None = None) -> list[dict]:
    """Active-fire detections inside each fire-relevant exposure zone. Skipped without FIRMS_MAP_KEY."""
    if not key:
        return []
    today = today or datetime.now(timezone.utc).date().isoformat()
    out = []
    for z in exposure.ZONES:
        if exposure.FIRE not in z["kinds"]:
            continue
        dlat = z["km"] / 111.0
        dlon = z["km"] / (111.0 * max(0.2, abs(math.cos(math.radians(z["lat"])))))
        url = FIRMS_URL.format(key=key, west=round(z["lon"] - dlon, 2), south=round(z["lat"] - dlat, 2),
                               east=round(z["lon"] + dlon, 2), north=round(z["lat"] + dlat, 2))
        rows = list(csv.DictReader(io.StringIO(get(url).text)))
        hits = [r for r in rows if r.get("confidence", "n") in ("n", "h", "nominal", "high")
                and exposure.haversine_km(float(r["latitude"]), float(r["longitude"]), z["lat"], z["lon"]) <= z["km"]]
        if len(hits) >= FIRMS_MIN_DETECTIONS:
            out.append(_row(id=f"firms:{z['name']}:{today}", source="firms", kind="fire", ts=f"{today}T00:00:00+00:00",
                            title=f"{len(hits)} satellite fire detections near {z['name']}", magnitude=len(hits), lat=z["lat"], lon=z["lon"],
                            region=z["name"], url="https://firms.modaps.eosdis.nasa.gov/map/", tickers=z["tickers"], zones=[z["name"]]))
    return out


# ---------------------------------------------------------------- news (GDELT)
def gdelt(get=default_get, sleep=time.sleep, per_query: int = 10) -> list[dict]:
    out, seen = [], set()
    for i, (label, q) in enumerate(GDELT_QUERIES):
        if i:
            sleep(6)  # GDELT allows about one request every five seconds
        url = (f"{GDELT_URL}?query={http_quote(q + ' sourcelang:english')}&mode=artlist&format=json&timespan=24h"
               f"&maxrecords={per_query}&sort=hybridrel")
        try:
            arts = get(url).json().get("articles", [])
        except Exception as exc:  # GDELT is flaky and returns non-JSON when busy; one query failing is fine
            print(f"events: gdelt {label} failed: {type(exc).__name__}")
            continue
        for a in arts:
            u = a.get("url", "")
            if not u or u in seen:
                continue
            seen.add(u)
            sd = a.get("seendate", "")
            ts = (datetime.strptime(sd, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).isoformat(timespec="seconds") if sd else "")
            out.append(_row(id="gdelt:" + hashlib.sha1(u.encode()).hexdigest()[:16], source="gdelt", kind=f"news-{label}", ts=ts,
                            title=a.get("title"), region=a.get("sourcecountry"), url=u, tickers=exposure.tickers_for_text(a.get("title", "")),
                            zones=[a.get("domain", "")]))
    return out


def http_quote(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")


# ---------------------------------------------------------------- sanctions lists
def parse_ofac(text: str) -> dict[str, dict]:
    """SDN.CSV -> {entity number: {name, type, program}}. The file has no header and uses -0- for blanks."""
    out = {}
    for r in csv.reader(io.StringIO(text)):
        if len(r) < 4 or not r[0].strip().isdigit():
            continue
        out[r[0].strip()] = {"name": r[1].strip(), "type": r[2].strip().strip("-0 ") or "entity", "program": r[3].strip()}
    return out


def ofac_new(get=default_get, seen_ids: set[str] | None = None, now: datetime | None = None):
    """(events for entries not in `seen_ids`, all current ids). With no baseline, nothing is reported as new."""
    entries = parse_ofac(get(OFAC_URL).text)
    ids = set(entries)
    if seen_ids is None:  # first run: record the baseline only
        return [], ids
    now = now or datetime.now(timezone.utc)
    out = [_row(id=f"ofac:{i}", source="ofac", kind="sanction", ts=now.isoformat(timespec="seconds"),
                title=f"OFAC adds {e['name']} ({e['type']}, {e['program']})", region=e["program"],
                url="https://sanctionssearch.ofac.treas.gov/", tickers=exposure.tickers_for_text(e["name"]))
           for i, e in sorted(entries.items()) if i not in seen_ids]
    return out, ids


def ofsi(get=default_get, today: datetime | None = None, days: int = SANCTIONS_RECENT_DAYS) -> list[dict]:
    """UK sanctions list entries designated in the last `days` days."""
    today = today or datetime.now(timezone.utc)
    cutoff = (today - timedelta(days=days)).date()
    out = []
    for _, el in ET.iterparse(io.BytesIO(get(OFSI_URL).content), events=("end",)):
        if el.tag != "Designation":
            continue
        raw = (el.findtext("DateDesignated") or "").strip()
        try:
            d = datetime.strptime(raw, "%d/%m/%Y").date()
        except ValueError:
            el.clear()
            continue
        if d >= cutoff:
            names = el.findall("./Names/Name")
            primary = next((n.findtext("Name6") for n in names if (n.findtext("NameType") or "").startswith("Primary")),
                           names[0].findtext("Name6") if names else "")
            uid = el.findtext("UniqueID") or ""
            regime = re.sub(r"\s*\(.*$", "", el.findtext("RegimeName") or "").strip()
            out.append(_row(id=f"ofsi:{uid}", source="ofsi", kind="sanction", ts=f"{d.isoformat()}T00:00:00+00:00",
                            title=f"UK designates {primary} ({el.findtext('IndividualEntityShip') or 'entity'}, {regime})",
                            region=regime, url="https://www.gov.uk/government/publications/the-uk-sanctions-list",
                            tickers=exposure.tickers_for_text(primary or "")))
        el.clear()
    return out
