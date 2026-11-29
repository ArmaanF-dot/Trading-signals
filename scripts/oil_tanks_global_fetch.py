"""Radar tank readings at the world's big oil storage hubs (free Sentinel-1, via Planetary Computer).

One-off research script, not part of the daily run. Needs:
    pip install rasterio scipy pyproj pystac-client planetary-computer

The Cushing retest (reports/oil_tank_multisource.md) found radar backscatter over floating-roof
tanks tracks fill: an emptier tank has its roof lower, so more radar bounces between roof and wall.
Here we repeat the reading at other hubs. Most have no free daily or weekly stock numbers to train
on, so the analysis (edge/oil_tanks_global.py) uses an index that needs no stock data at all.

Per hub:
1. Find tanks: bright, round blobs in the median red band of low-cloud Sentinel-2 scenes from
   2023-2025 (cloudy pixels masked, so cloudy places like Singapore still work).
2. For every Sentinel-1 RTC pass since 2016: mean and peak VV backscatter (dB) over each tank
   (tank grown by two pixels), minus the scene median, plus the orbit (geometry differs by orbit).

Output: data/oil_tanks/global/<hub>_s1.csv.gz (rows = passes, columns v<id>/x<id>) and
data/oil_tanks/global/<hub>_tanks.csv (tank centres, sizes).
"""
import concurrent.futures as cf
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import oil_tanks_multi_fetch as F  # noqa: E402

OUT = Path("data/oil_tanks/global")
START, END = "2016-01-01", "2026-11-29"
# lon/lat boxes around the main tank farms
HUBS = {
    "rotterdam": (4.00, 51.92, 4.20, 51.98),     # Europoort / Maasvlakte
    "fujairah": (56.33, 25.17, 56.39, 25.24),    # Fujairah oil terminals (town to the south left out)
    "singapore": (103.66, 1.24, 103.74, 1.30),   # Jurong Island
    "qingdao": (120.15, 35.93, 120.27, 36.02),   # Huangdao
    "ningbo": (121.95, 29.85, 122.10, 29.97),    # Daxie / Zhoushan
    "houston": (-95.22, 29.70, -95.05, 29.78),   # Houston Ship Channel
    "stjames": (-90.92, 29.98, -90.80, 30.06),   # St James, Louisiana
}


def hub_grid(bounds):
    from pyproj import Transformer
    from rasterio.transform import from_origin
    lon = (bounds[0] + bounds[2]) / 2
    lat = (bounds[1] + bounds[3]) / 2
    epsg = (32600 if lat >= 0 else 32700) + int((lon + 180) // 6) + 1
    t = Transformer.from_crs(4326, epsg, always_xy=True)
    xs, ys = zip(*[t.transform(x, y) for x in bounds[0::2] for y in bounds[1::2]])
    x0, y1 = np.floor(min(xs) / 10) * 10, np.ceil(max(ys) / 10) * 10
    w, h = int(np.ceil((max(xs) - x0) / 10)), int(np.ceil((y1 - min(ys)) / 10))
    return epsg, from_origin(x0, y1, 10, 10), w, h


def search(collection, bounds, dt, query=None):
    import planetary_computer as pc
    from pystac_client import Client
    c = Client.open(F.STAC, modifier=pc.sign_inplace)
    return list(c.search(collections=[collection], bbox=bounds, datetime=dt, query=query).items())


def read(item, assets, grid, resampling):
    import planetary_computer as pc
    import rasterio
    from rasterio.vrt import WarpedVRT
    epsg, transform, w, h = grid
    item = pc.sign(item)
    out = {}
    for name in assets:
        for attempt in range(3):
            try:
                with rasterio.open(item.assets[name].href) as src, WarpedVRT(
                        src, crs=epsg, transform=transform, width=w, height=h, resampling=resampling,
                        nodata=src.nodata if src.nodata is not None else 0) as vrt:
                    out[name] = vrt.read(1)
                break
            except Exception:
                if attempt == 2:
                    return None
    return out


def find_tanks(red, pct=90):
    """Round bright blobs 12-1000 pixels (tanks about 40-350 m across) that sit in farms.

    Bright = above the 90th percentile of the scene (and above 0.18 reflectance). Round = near-square
    bounding box, filling over 60% of it. In a farm = at least three other candidates within 400 m,
    which drops most lone bright roofs in towns. Some misses and false hits remain; the analysis
    weights tanks by how well they move together, so stray objects count for little.
    """
    from scipy import ndimage as ndi
    r = np.nan_to_num(red, nan=np.nanmedian(red))
    m = ndi.binary_opening(r > max(1800.0, np.percentile(r, pct)), iterations=1)
    lab, n = ndi.label(m)
    keep = np.zeros(n + 1, bool)
    ids, cents = [], []
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        area = (lab[sl] == i).sum()
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if 12 <= area <= 1000 and 0.7 <= h / w <= 1.4 and area / (h * w) > 0.6:
            ids.append(i)
            cents.append(((sl[0].start + sl[0].stop) / 2, (sl[1].start + sl[1].stop) / 2))
    if cents:
        c = np.array(cents)
        d = np.hypot(c[:, 0, None] - c[None, :, 0], c[:, 1, None] - c[None, :, 1])
        keep[np.array(ids)[(d < 40).sum(1) - 1 >= 3]] = True
    lab, _ = ndi.label(keep[lab])
    return lab


def hub(name, bounds):
    from rasterio.enums import Resampling as R
    from scipy import ndimage as ndi
    grid = hub_grid(bounds)
    s2 = search("sentinel-2-l2a", bounds, "2023-01-01/2025-12-31", {"eo:cloud_cover": {"lt": 40}})
    s2 = sorted(s2, key=lambda i: i.properties["eo:cloud_cover"])[:60]
    with cf.ThreadPoolExecutor(12) as ex:
        reads = [r for r in ex.map(lambda it: read(it, ["B04", "SCL"], grid, R.nearest), s2) if r]
    stack = []
    for it, r in zip(s2, reads):
        b = r["B04"].astype(float)
        if float(it.properties.get("s2:processing_baseline", "0")) >= 4.0:
            b -= 1000
        b[np.isin(r["SCL"], F.S2_BAD)] = np.nan
        stack.append(b)
    red = np.nanmedian(np.stack(stack), 0)
    lab = find_tanks(red)
    ids = range(1, lab.max() + 1)
    print(name, "tanks", lab.max(), "from", len(stack), "optical scenes", flush=True)
    com = ndi.center_of_mass(lab > 0, lab, list(ids))
    pd.DataFrame({"tank": list(ids), "row": [c[0] for c in com], "col": [c[1] for c in com],
                  "pixels": ndi.sum(lab > 0, lab, list(ids)).astype(int)}).to_csv(OUT / f"{name}_tanks.csv", index=False)
    np.savez_compressed(OUT / f"{name}_tanks.npz", labels=lab.astype(np.int16))
    ring = {i: ndi.binary_dilation(lab == i, iterations=2) for i in ids}

    s1 = search("sentinel-1-rtc", bounds, f"{START}/{END}")
    print(name, "radar passes", len(s1), flush=True)

    def one(it):
        r = read(it, ["vv"], grid, R.bilinear)
        if r is None:
            return None
        vv = r["vv"].astype(float)
        if (vv <= 0).mean() > 0.2:
            return None
        db = 10 * np.log10(np.clip(vv, 1e-6, None))
        base = np.median(db[vv > 0])
        row = {"id": it.id, "date": it.datetime.strftime("%Y%m%d"),
               "orbit": f"{it.properties['sat:orbit_state'][0]}{it.properties['sat:relative_orbit']}"}
        for i in ids:
            a = vv[ring[i]]
            if (a <= 0).any():
                continue
            row[f"v{i}"] = round(float(10 * np.log10(a.mean()) - base), 3)
            row[f"x{i}"] = round(float(10 * np.log10(a.max()) - base), 3)
        return row

    with cf.ThreadPoolExecutor(12) as ex:
        rows = [r for r in ex.map(one, s1) if r]
    pd.DataFrame(rows).to_csv(OUT / f"{name}_s1.csv.gz", index=False)
    print(name, "rows", len(rows), flush=True)


def main(names=None):
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "4")
    OUT.mkdir(parents=True, exist_ok=True)
    for name, b in HUBS.items():
        if names and name not in names:
            continue
        hub(name, b)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
