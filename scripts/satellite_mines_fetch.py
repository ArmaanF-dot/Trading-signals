"""Build data/satellite/mine_activity.csv: how much open-pit ground moved between clear Sentinel-2 scenes.

One-off research script. Needs: pip install rasterio pystac-client. No keys (Earth Search on AWS).

For each mine box, every Sentinel-2 L2A scene since 2017 with under 10% cloud over the tile is
read in a window at 40 m (every 4th pixel) for red, NIR, SWIR1 and the scene classification layer.
A scene is kept if under 1% of the window is cloud, shadow or no-data. Bare ground is NDVI < 0.2.
Activity between two consecutive kept scenes, at most 40 days apart: the share of pixels bare in
both whose SWIR/NIR normalised difference moved by more than 0.08. Moving rock, new benches and
stockpiles change that ratio; a quiet pit does not. Each row is stamped with the later scene date.
"""
import concurrent.futures as cf
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pystac_client
import rasterio
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

MINES = {
    "morenci": ("FCX", (-109.42, 33.00, -109.28, 33.14)),
    "bagdad": ("FCX", (-113.25, 34.55, -113.17, 34.62)),
    "toquepala": ("SCCO", (-70.65, -17.28, -70.57, -17.20)),
    "cuajone": ("SCCO", (-70.74, -17.07, -70.68, -17.01)),
    "buenavista": ("SCCO", (-110.40, 30.92, -110.24, 31.00)),
    "mountain_pass": ("MP", (-115.555, 35.465, -115.515, 35.495)),
    "north_antelope": ("BTU", (-105.50, 43.40, -105.25, 43.80)),
    "rochester": ("CDE", (-118.19, 40.25, -118.11, 40.31)),
}
OUT = Path("data/satellite/mine_activity.csv")
import os
os.environ.setdefault("GDAL_HTTP_TIMEOUT", "30")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "2")
os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
STEP = 4
BAD = [0, 1, 3, 8, 9, 10]
MAX_GAP = 40
THRESH = 0.08


def window(item, b):
    arrs = {}
    for key in ["red", "nir", "swir16", "scl"]:
        with rasterio.open(item.assets[key].href) as src:
            bb = transform_bounds("EPSG:4326", src.crs, *b)
            w = from_bounds(*bb, transform=src.transform)
            res = 20 if key in ("swir16", "scl") else 10
            h, wd = int(round(w.height)), int(round(w.width))
            oh, ow = max(h // (STEP * (res // 10)), 1), max(wd // (STEP * (res // 10)), 1)
            arrs[key] = src.read(1, window=w, out_shape=(oh, ow), boundless=True, fill_value=0, resampling=rasterio.enums.Resampling.nearest)
    n = min(a.shape[0] for a in arrs.values()), min(a.shape[1] for a in arrs.values())
    return {k: v[:n[0], :n[1]].astype("float32") for k, v in arrs.items()}


def scene(item, b):
    try:
        a = window(item, b)
    except Exception as e:  # noqa: BLE001
        print("fail", item.id, e, file=sys.stderr)
        return None
    bad = np.isin(a["scl"], BAD) | (a["red"] == 0)
    if bad.mean() > 0.01:
        return None
    red, nir, sw = a["red"] / 1e4, a["nir"] / 1e4, a["swir16"] / 1e4
    ndvi = (nir - red) / np.maximum(nir + red, 1e-6)
    ndsi = (sw - nir) / np.maximum(sw + nir, 1e-6)
    return dict(id=item.id, date=item.datetime.date(), bare=ndvi < 0.2, ndsi=ndsi)


def main(only=None):
    cat = pystac_client.Client.open("https://earth-search.aws.element84.com/v1")
    rows = []
    for name, (ticker, b) in MINES.items():
        if only and name != only:
            continue
        items = list(cat.search(collections=["sentinel-2-l2a"], bbox=list(b), datetime="2017-01-01/2026-11-20",
                                query={"eo:cloud_cover": {"lt": 10}}).items())
        # one scene per date (overlaps between tiles)
        seen, uniq = set(), []
        for it in sorted(items, key=lambda i: i.datetime):
            if it.datetime.date() not in seen:
                seen.add(it.datetime.date()); uniq.append(it)
        print(name, len(uniq), "candidate scenes", file=sys.stderr)
        with cf.ThreadPoolExecutor(40) as ex:
            scenes = [s for s in ex.map(lambda i: scene(i, b), uniq) if s]
        print(name, len(scenes), "clear scenes", file=sys.stderr)
        for prev, cur in zip(scenes, scenes[1:]):
            gap = (cur["date"] - prev["date"]).days
            if gap > MAX_GAP or prev["ndsi"].shape != cur["ndsi"].shape:
                continue
            both = prev["bare"] & cur["bare"]
            if both.sum() < 100:
                continue
            d = np.abs(cur["ndsi"] - prev["ndsi"])[both]
            rows.append(dict(mine=name, ticker=ticker, date=cur["date"], prev=prev["date"], gap=gap,
                             bare_px=int(both.sum()), moved=float((d > THRESH).mean()),
                             mean_abs=float(d.mean())))
    out = pd.DataFrame(rows)
    global OUT
    if only:
        OUT = OUT.with_name(f"mine_{only}.csv")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, float_format="%.5f")
    print("wrote", OUT, len(out), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
