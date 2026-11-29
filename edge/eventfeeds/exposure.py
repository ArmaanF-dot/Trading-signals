"""Hand-made map from where something happened to the listed companies it could touch.

This is deliberately small and legible. A match means "worth a look", never "buy" or "sell".
Zones are circles (centre latitude, longitude, radius in km); `kinds` limits which event types apply.
"""
import math
import re

QUAKE, STORM, FIRE = "quake", "storm", "fire"

ZONES = [
    {"name": "Taiwan chip fabs", "lat": 24.8, "lon": 121.0, "km": 200, "kinds": {QUAKE, STORM}, "tickers": ["TSM", "UMC"]},
    {"name": "South Korea chip fabs", "lat": 37.2, "lon": 127.1, "km": 150, "kinds": {QUAKE, STORM}, "tickers": ["005930.KS", "000660.KS"]},
    {"name": "Kyushu chip and sensor fabs", "lat": 32.8, "lon": 130.8, "km": 150, "kinds": {QUAKE, STORM}, "tickers": ["SONY", "TSM"]},
    {"name": "US Gulf Coast refining", "lat": 29.7, "lon": -94.0, "km": 250, "kinds": {STORM, FIRE, QUAKE}, "tickers": ["VLO", "MPC", "PSX", "XOM"]},
    {"name": "Cushing oil hub", "lat": 36.0, "lon": -96.8, "km": 150, "kinds": {QUAKE, FIRE, STORM}, "tickers": ["USO", "OXY"]},
    {"name": "Chile copper belt", "lat": -23.5, "lon": -68.9, "km": 400, "kinds": {QUAKE, FIRE}, "tickers": ["FCX", "SCCO"]},
    {"name": "Peru copper belt", "lat": -14.0, "lon": -72.0, "km": 300, "kinds": {QUAKE, FIRE}, "tickers": ["SCCO", "FCX"]},
    {"name": "Pilbara iron ore", "lat": -22.5, "lon": 118.5, "km": 300, "kinds": {STORM, FIRE, QUAKE}, "tickers": ["BHP", "RIO", "VALE"]},
    {"name": "California utilities", "lat": 37.5, "lon": -121.5, "km": 350, "kinds": {FIRE, QUAKE}, "tickers": ["PCG", "EIX"]},
    {"name": "Florida insurers", "lat": 27.8, "lon": -82.0, "km": 300, "kinds": {STORM}, "tickers": ["ALL", "PGR"]},
    {"name": "Alberta oil sands", "lat": 57.0, "lon": -111.5, "km": 250, "kinds": {FIRE}, "tickers": ["SU", "CNQ"]},
]

# US National Weather Service alerts carry no coordinates, only zone codes, so exposure is by state.
NWS_STATES = {
    "TX": ("Texas energy", ["XOM", "VLO", "MPC", "PSX"]),
    "LA": ("Louisiana energy", ["VLO", "MPC", "PSX"]),
    "FL": ("Florida insurers", ["ALL", "PGR"]),
    "CA": ("California utilities", ["PCG", "EIX"]),
}
# Only the alert types that can plausibly move a company are linked.
NWS_EXPOSING = {"Hurricane Warning", "Tropical Storm Warning", "Storm Surge Warning", "Typhoon Warning",
                "Blizzard Warning", "Ice Storm Warning", "Winter Storm Warning", "Extreme Cold Warning",
                "Excessive Heat Warning", "Flash Flood Emergency", "Red Flag Warning", "Extreme Wind Warning"}

# Company and commodity names that appear in headlines. Word-boundary, case-sensitive for names.
KEYWORDS = {
    "TSMC": ["TSM"], "Taiwan Semiconductor": ["TSM"], "Nvidia": ["NVDA"], "Apple": ["AAPL"], "Tesla": ["TSLA"],
    "Microsoft": ["MSFT"], "Amazon": ["AMZN"], "Alphabet": ["GOOGL"], "Meta": ["META"], "Intel": ["INTC"],
    "Boeing": ["BA"], "Exxon": ["XOM"], "Chevron": ["CVX"], "Shell": ["SHEL"], "BP": ["BP"], "TotalEnergies": ["TTE"],
    "Glencore": ["GLEN.L"], "Rio Tinto": ["RIO"], "BHP": ["BHP"], "Freeport": ["FCX"], "Maersk": ["MAERSK-B.CO"],
    "Samsung": ["005930.KS"], "Huawei": [], "Rosneft": [], "Lukoil": [], "Gazprom": [],
}

_WORDS = {k: re.compile(rf"\b{re.escape(k)}\b") for k in KEYWORDS}


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def zones_for(kind: str, lat: float | None, lon: float | None) -> list[dict]:
    if lat is None or lon is None:
        return []
    return [z for z in ZONES if kind in z["kinds"] and haversine_km(lat, lon, z["lat"], z["lon"]) <= z["km"]]


def tickers_for_point(kind: str, lat, lon) -> tuple[list[str], list[str]]:
    """(tickers, zone names) for a point event."""
    zs = zones_for(kind, lat, lon)
    seen: list[str] = []
    for z in zs:
        for t in z["tickers"]:
            if t not in seen:
                seen.append(t)
    return seen, [z["name"] for z in zs]


def tickers_for_nws(event: str, states: set[str]) -> tuple[list[str], list[str]]:
    if event not in NWS_EXPOSING:
        return [], []
    seen: list[str] = []
    names: list[str] = []
    for st in sorted(states):
        if st in NWS_STATES:
            label, ts = NWS_STATES[st]
            names.append(label)
            seen += [t for t in ts if t not in seen]
    return seen, names


def tickers_for_text(text: str) -> list[str]:
    out: list[str] = []
    for k, rx in _WORDS.items():
        if rx.search(text or ""):
            out += [t for t in KEYWORDS[k] if t not in out]
    return out
