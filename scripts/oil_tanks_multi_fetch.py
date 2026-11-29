"""Per-tank fill readings at Cushing from every free imagery source we can reach.

One-off research script, not part of the daily run. Needs:
    pip install rasterio scipy pyproj pystac-client planetary-computer
No keys: Microsoft Planetary Computer hands out free read tokens for its public archives.

Sources (all over the same Cushing tank-farm box, resampled onto one 10 m UTM 14N grid):
- Sentinel-2 L2A, both tiles that cover the farm (14SQE, 14SPE), 2016 onwards, 10 m.
- Landsat 7, 8 and 9 Collection 2 Level-2, 30 m (blurred onto the 10 m grid).
- Sentinel-1 RTC radar (VV/VH backscatter), 10 m, sees through cloud.

The earlier study (scripts/oil_tanks_fetch.py) threw away any Sentinel-2 scene with a speck of
cloud over the whole farm. Here a scene counts for every tank that is clear in it, so a half-cloudy
day still gives readings for the clear half.

Steps:
1. Search the STAC catalogue for every item over the box.
2. Read a small window from each item (cached as .npz under OIL_TANK_CACHE).
3. Find tanks once, as in the first study, on the median red band of clear high-sun Sentinel-2 days.
4. Per item and tank, write one reading per sensor feature, or blank when that tank is clouded.

Output: data/oil_tanks/multi/{s2,landsat,s1}.csv.gz, one row per item, columns t<id> per tank.
"""
import concurrent.futures as cf
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
BOUNDS = (-96.79, 35.905, -96.705, 35.985)  # lon/lat box over the Cushing tank farm
START, END = "2016-01-01", "2026-11-29"
CACHE = Path(os.environ.get("OIL_TANK_CACHE", "/tmp/oil_tank_multi"))
OUT = Path("data/oil_tanks/multi")
CRS = 32614
RES = 10.0
TOWN_ROWS = 240  # window rows north of this are Cushing town, not tank farm
S2_BAD = [0, 1, 3, 8, 9, 10, 11]  # no data, saturated, cloud shadow, clouds, cirrus, snow
LS_BAD_BITS = 0b111111  # fill, dilated cloud, cirrus, cloud, cloud shadow, snow


def grid():
    from pyproj import Transformer
    from rasterio.transform import from_origin
    t = Transformer.from_crs(4326, CRS, always_xy=True)
    x0, y0 = t.transform(BOUNDS[0], BOUNDS[1])
    x1, y1 = t.transform(BOUNDS[2], BOUNDS[3])
    x0, y1 = np.floor(x0 / RES) * RES, np.ceil(y1 / RES) * RES
    w, h = int(np.ceil((x1 - x0) / RES)), int(np.ceil((y1 - y0) / RES))
    return from_origin(x0, y1, RES, RES), w, h


def search(collection, query=None):
    import planetary_computer as pc
    from pystac_client import Client
    c = Client.open(STAC, modifier=pc.sign_inplace)
    return list(c.search(collections=[collection], bbox=BOUNDS, datetime=f"{START}/{END}", query=query).items())


def read_assets(item, assets, resampling):
    """Read assets of a STAC item onto the common grid. Returns dict name -> array."""
    import planetary_computer as pc
    import rasterio
    from rasterio.vrt import WarpedVRT
    transform, w, h = grid()
    item = pc.sign(item)
    out = {}
    for name in assets:
        rs = resampling if name not in ("SCL", "qa_pixel") else rasterio.enums.Resampling.nearest
        for attempt in range(3):
            try:
                with rasterio.open(item.assets[name].href) as src, WarpedVRT(
                        src, crs=CRS, transform=transform, width=w, height=h, resampling=rs,
                        src_nodata=src.nodata, nodata=src.nodata if src.nodata is not None else 0) as vrt:
                    out[name] = vrt.read(1)
                break
            except Exception:
                if attempt == 2:
                    raise
    return out


def cached(kind, item, assets, resampling):
    path = CACHE / kind / f"{item.id}.npz"
    if path.exists():
        return path
    try:
        arr = read_assets(item, assets, resampling)
    except Exception as e:  # a few archive files are broken; skip them
        print("skip", item.id, str(e)[:80])
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **arr)
    return path


def fetch(kind, items, assets, resampling, workers=12):
    with cf.ThreadPoolExecutor(workers) as ex:
        return list(ex.map(lambda it: cached(kind, it, assets, resampling), items))


def find_tanks(summer_median, threshold=3000):
    from scipy import ndimage as ndi
    m = ndi.binary_opening(summer_median > threshold, iterations=1)
    lab, n = ndi.label(m)
    keep = np.zeros(n + 1, bool)
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        area = (lab[sl] == i).sum()
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if 12 <= area <= 200 and 0.5 <= h / w <= 2 and area / (h * w) > 0.55 and sl[0].start > TOWN_ROWS:
            keep[i] = True
    lab, _ = ndi.label(keep[lab])
    return lab


def s2_red(npz, baseline):
    b = npz["B04"].astype(float)
    if baseline >= 4.0:  # processing baseline 04.00 (Jan 2022) added a +1000 offset
        b = b - 1000.0
    return b


def main():
    from scipy import ndimage as ndi
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "4")
    OUT.mkdir(parents=True, exist_ok=True)
    R = __import__("rasterio").enums.Resampling

    # Sentinel-2: one item per date (the two tiles are the same pass), prefer the fuller one.
    s2 = [i for i in search("sentinel-2-l2a") if i.properties["eo:cloud_cover"] < 95]
    s2.sort(key=lambda i: (i.datetime.date(), i.properties["s2:nodata_pixel_percentage"]))
    s2 = list({i.datetime.date(): i for i in reversed(s2)}.values())
    print("sentinel-2 dates", len(s2))
    s2_paths = fetch("s2", s2, ["B04", "SCL"], R.nearest)

    ls = search("landsat-c2-l2", {"platform": {"in": ["landsat-7", "landsat-8", "landsat-9"]}})
    ls = [i for i in ls if i.properties["eo:cloud_cover"] < 95]
    print("landsat items", len(ls))
    ls_paths = fetch("landsat", ls, ["red", "qa_pixel"], R.bilinear)

    s1 = [i for i in search("sentinel-1-rtc") if i.properties.get("sat:relative_orbit") == 34]
    print("sentinel-1 items", len(s1))
    s1_paths = fetch("s1", s1, ["vv", "vh"], R.bilinear, workers=6)

    # Tanks: median red of clear, high-sun Sentinel-2 days (whole window clear).
    meta = []
    for it, p in zip(s2, s2_paths):
        if p is None:
            continue
        z = np.load(p)
        meta.append(dict(item=it, path=p, sun_el=90 - it.properties["s2:mean_solar_zenith"],
                         baseline=float(it.properties["s2:processing_baseline"]),
                         clear_frac=1 - np.isin(z["SCL"], S2_BAD).mean()))
    summer = [m for m in meta if m["sun_el"] > 62 and m["clear_frac"] > 0.995]
    median = np.median(np.stack([s2_red(np.load(m["path"]), m["baseline"]) for m in summer]), 0)
    lab = find_tanks(median)
    ids = range(1, lab.max() + 1)
    core = {i: lab == i for i in ids}
    ring1 = {i: ndi.binary_dilation(core[i], iterations=1) for i in ids}
    guard = {i: ndi.binary_dilation(core[i], iterations=3) for i in ids}
    ref = {i: median[core[i]].mean() for i in ids}
    print(f"{len(summer)} summer scenes, {lab.max()} tanks")
    np.savez_compressed(OUT / "tanks.npz", labels=lab.astype(np.int16), median=median.astype(np.float32))

    # Sentinel-2 readings: shadow share (as before) and mean brightness relative to the summer look.
    rows = []
    for m in meta:
        z = np.load(m["path"])
        b, bad = s2_red(z, m["baseline"]), np.isin(z["SCL"], S2_BAD)
        r = {"id": m["item"].id, "date": m["item"].datetime.strftime("%Y%m%d"), "sun_el": round(m["sun_el"], 3),
             "sun_az": round(m["item"].properties["s2:mean_solar_azimuth"], 2), "clear_frac": round(m["clear_frac"], 4)}
        for i in ids:
            if bad[guard[i]].any():
                continue
            px = b[ring1[i]]
            r[f"t{i}"] = round(float((px < 0.45 * ref[i]).mean()), 4)
            r[f"m{i}"] = round(float(b[core[i]].mean() / ref[i]), 4)
        rows.append(r)
    pd.DataFrame(rows).to_csv(OUT / "s2.csv.gz", index=False)
    print("s2 rows", len(rows))

    # Landsat readings: mean red over the tank relative to that tank's clear summer Landsat median.
    lmeta = []
    for it, p in zip(ls, ls_paths):
        if p is None:
            continue
        z = np.load(p)
        red = z["red"].astype(float) * 2.75e-5 - 0.2
        bad = (z["qa_pixel"].astype(np.int64) & LS_BAD_BITS) > 0
        bad |= z["red"] == 0
        lmeta.append(dict(item=it, red=red, bad=bad, sun_el=it.properties["view:sun_elevation"]))
    lsum = [m["red"] for m in lmeta if m["sun_el"] > 62 and m["bad"].mean() < 0.005]
    lmed = np.median(np.stack(lsum), 0)
    lref = {i: lmed[core[i]].mean() for i in ids}
    rows = []
    for m in lmeta:
        it = m["item"]
        r = {"id": it.id, "date": it.datetime.strftime("%Y%m%d"), "platform": it.properties["platform"],
             "sun_el": round(m["sun_el"], 3), "sun_az": round(it.properties["view:sun_azimuth"], 2)}
        for i in ids:
            if m["bad"][guard[i]].any():
                continue
            r[f"m{i}"] = round(float(m["red"][core[i]].mean() / lref[i]), 4)
        rows.append(r)
    pd.DataFrame(rows).to_csv(OUT / "landsat.csv.gz", index=False)
    print("landsat rows", len(rows), "from", len(lsum), "summer scenes")

    # Sentinel-1 readings: backscatter over the tank in dB, minus the scene's median (calibration drift).
    ring2 = {i: ndi.binary_dilation(core[i], iterations=2) for i in ids}
    rows = []
    for it, p in zip(s1, s1_paths):
        if p is None:
            continue
        z = np.load(p)
        vv, vh = z["vv"].astype(float), z["vh"].astype(float)
        if not np.isfinite(vv).any() or (vv <= 0).mean() > 0.2:
            continue
        db = lambda x: 10 * np.log10(np.clip(x, 1e-6, None))
        bvv, bvh = np.nanmedian(db(vv[vv > 0])), np.nanmedian(db(vh[vh > 0]))
        r = {"id": it.id, "date": it.datetime.strftime("%Y%m%d"), "platform": it.id[:3]}
        for i in ids:
            a, c = vv[ring2[i]], vh[ring2[i]]
            if (a <= 0).any():
                continue
            r[f"v{i}"] = round(float(db(a.mean()) - bvv), 3)
            r[f"x{i}"] = round(float(db(a.max()) - bvv), 3)
            r[f"h{i}"] = round(float(db(c.mean()) - bvh), 3)
        rows.append(r)
    pd.DataFrame(rows).to_csv(OUT / "s1.csv.gz", index=False)
    print("s1 rows", len(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
