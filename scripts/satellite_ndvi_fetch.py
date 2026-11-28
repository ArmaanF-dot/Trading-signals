"""Build data/satellite/cornbelt_ndvi.csv: Corn Belt cropland NDVI from free MODIS (MOD13Q1).

One-off research script, not part of the daily run. Needs: pip install rasterio pystac-client
planetary-computer. No keys: Microsoft Planetary Computer hands out anonymous read tokens.

MOD13Q1 is a 16-day, 250 m, cloud-screened NDVI composite, 2000 onwards. We read each composite
at 1 km (the COG overview) for the four MODIS tiles that cover the US Corn Belt, keep only
cropland pixels inside the box below, and average.

Cropland mask (built once, from 2001-2005 composites, before any test period): row crops are bare
in April and at peak green in late July. A pixel counts as cropland when its mean late-July NDVI is
at least 0.7 and at least 0.4 above its mean mid-April NDVI. Forest and pasture green up earlier,
so they fail the gap test.
"""
import concurrent.futures as cf
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import planetary_computer as pc
import pystac_client
import rasterio
from rasterio.warp import transform

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
TILES = ["h10v04", "h11v04", "h10v05", "h11v05"]
BOX = (-100.0, 37.0, -83.0, 46.0)  # lon/lat: Nebraska and the Dakotas' east edge to Ohio
DOY_FIRST, DOY_LAST = 97, 289  # April to mid-October composites
OUT = Path("data/satellite/cornbelt_ndvi.csv")
DEC = 4  # 250 m -> 1 km
ASSET = "250m_16_days_NDVI"


def items(first=2000, last=2026):
    cat = pystac_client.Client.open(STAC, modifier=pc.sign_inplace)
    out = []
    for y in range(first, last + 1):
        for it in cat.search(collections=["modis-13Q1-061"], bbox=BOX, datetime=f"{y}-03-25/{y}-10-31").items():
            tile = it.id.split(".")[2]
            doy = int(it.id.split(".")[1][5:])
            if tile in TILES and it.id.startswith("MOD13Q1") and DOY_FIRST <= doy <= DOY_LAST:
                out.append(dict(tile=tile, year=y, doy=doy, href=it.assets[ASSET].href))
    return pd.DataFrame(out)


def read(href):
    with rasterio.open(pc.sign(href)) as src:
        a = src.read(1, out_shape=(src.height // DEC, src.width // DEC)).astype("float32")
        tr = src.transform * src.transform.scale(DEC, DEC)
        crs = src.crs
    a[(a < -2000) | (a > 10000)] = np.nan
    return a / 10000.0, tr, crs


def box_mask(tr, crs, shape):
    rows, cols = np.mgrid[0:shape[0], 0:shape[1]]
    xs, ys = rasterio.transform.xy(tr, rows.ravel(), cols.ravel())
    lon, lat = transform(crs, "EPSG:4326", xs, ys)
    lon, lat = np.array(lon).reshape(shape), np.array(lat).reshape(shape)
    return (lon >= BOX[0]) & (lon <= BOX[2]) & (lat >= BOX[1]) & (lat <= BOX[3])


def crop_masks(df):
    masks = {}
    for tile in TILES:
        t = df[(df.tile == tile) & df.year.between(2001, 2005)]
        april = [read(h)[0] for h in t[t.doy.isin([97, 113])].href]
        july = [read(h)[0] for h in t[t.doy.isin([209])].href]
        _, tr, crs = read(t.href.iloc[0])
        a, j = np.nanmean(april, axis=0), np.nanmean(july, axis=0)
        m = (j >= 0.7) & (j - a >= 0.4) & box_mask(tr, crs, j.shape)
        masks[tile] = m
        print(tile, "crop pixels", int(m.sum()), file=sys.stderr)
    return masks


def main():
    df = items()
    print(len(df), "composites", file=sys.stderr)
    masks = crop_masks(df)

    def one(r):
        try:
            a = read(r.href)[0]
            v = a[masks[r.tile]]
            return dict(tile=r.tile, year=r.year, doy=r.doy, ndvi=float(np.nanmean(v)),
                        valid=float(np.isfinite(v).mean()), n=int(masks[r.tile].sum()))
        except Exception as e:  # noqa: BLE001 - report and carry on
            print("fail", r.href[:90], e, file=sys.stderr)
            return None

    with cf.ThreadPoolExecutor(12) as ex:
        rows = [x for x in ex.map(one, df.itertuples()) if x]
    out = pd.DataFrame(rows).sort_values(["year", "doy", "tile"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, float_format="%.5f")
    print("wrote", OUT, len(out), file=sys.stderr)


if __name__ == "__main__":
    main()
