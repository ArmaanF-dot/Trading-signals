"""EIA-930 hourly grid data (free bulk files) aggregated to daily lower-48 gas-fired and wind generation.

Uses the "(Adjusted)" columns, which EIA fills and corrects after the fact. A real-time user would see the
raw feed, so the history is slightly cleaner than what was knowable on the day (flagged in the report).
"""
from pathlib import Path

import pandas as pd
import requests

URL = "https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_{y}_{half}.csv"
COLS = {"Demand (MW) (Adjusted)": "demand", "Net Generation (MW) from Natural Gas (Adjusted)": "gas",
        "Net Generation (MW) from Wind (Adjusted)": "wind", "Net Generation (MW) from Solar (Adjusted)": "solar",
        "Net Generation (MW) from Coal (Adjusted)": "coal",
        # EIA split wind and solar by battery integration from mid-2024; the parts are summed in aggregate_chunk
        "Net Generation (MW) from Wind without Integrated Battery Storage (Adjusted)": "wind_a",
        "Net Generation (MW) from Wind with Integrated Battery Storage (Adjusted)": "wind_b",
        "Net Generation (MW) from Solar without Integrated Battery Storage (Adjusted)": "solar_a",
        "Net Generation (MW) from Solar witho Integrated Battery Storage (Adjusted)": "solar_b",
        "Net Generation (MW) from Solar with Integrated Battery Storage (Adjusted)": "solar_c"}
OUT = Path("data/energy_cache/eia930_daily.csv")


def aggregate_chunk(df: pd.DataFrame) -> pd.DataFrame:
    """Sum hourly MW across balancing authorities into GWh per Data Date."""
    d = df.reindex(columns=["Data Date"] + list(COLS)).rename(columns=COLS)
    d["Data Date"] = pd.to_datetime(d["Data Date"], format="%m/%d/%Y")
    for c in COLS.values():
        d[c] = pd.to_numeric(d[c], errors="coerce")
    daily = d.groupby("Data Date")[list(COLS.values())].sum(min_count=1) / 1000.0
    for fuel, parts in (("wind", ["wind_a", "wind_b"]), ("solar", ["solar_a", "solar_b", "solar_c"])):
        split = daily[parts].sum(axis=1, min_count=1)
        daily[fuel] = daily[fuel].fillna(split)
    return daily[["demand", "gas", "wind", "solar", "coal"]]


def fetch_file(y: int, half: str, tmp: Path) -> pd.DataFrame | None:
    path = tmp / f"{y}_{half}.csv"
    for _ in range(3):
        try:
            with requests.get(URL.format(y=y, half=half), headers={"User-Agent": "Mozilla/5.0"}, stream=True, timeout=180) as r:
                if r.status_code != 200:
                    return None
                with open(path, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            break
        except requests.RequestException:
            continue
    else:
        return None
    wanted = {"Data Date", *COLS}
    parts = [aggregate_chunk(c) for c in pd.read_csv(path, usecols=lambda c: c in wanted, chunksize=300_000, low_memory=False)]
    path.unlink()
    out = pd.concat(parts).groupby(level=0).sum(min_count=1)
    return out


def build(tmp: Path) -> pd.DataFrame:
    tmp.mkdir(parents=True, exist_ok=True)
    frames = []
    for y in range(2018, 2027):
        for half in ("Jan_Jun", "Jul_Dec"):
            if (y, half) == (2018, "Jan_Jun"):
                continue
            cached = tmp / f"{y}_{half}.daily.csv"
            if cached.exists():
                frames.append(pd.read_csv(cached, index_col=0, parse_dates=True))
                continue
            f = fetch_file(y, half, tmp)
            if f is not None:
                f.to_csv(cached)
            print(y, half, "ok" if f is not None else "missing", flush=True)
            if f is not None:
                frames.append(f)
    df = pd.concat(frames).groupby(level=0).sum(min_count=1).sort_index()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT)
    return df


if __name__ == "__main__":
    import sys
    build(Path(sys.argv[1]))
