"""Experiment: run Sentinel-2 through an AI super-resolution model (10 m -> 2.5 m), then re-read tanks.

One-off research script. Needs the packages of scripts/oil_tanks_multi_fetch.py plus
    pip install torch --index-url https://download.pytorch.org/whl/cpu
    pip install sen2sr mlstac safetensors
Model: SEN2SRLite, RGB+NIR x4 variant (ESA OpenSR, CC0 weights on Hugging Face). It is trained to
stay consistent with the 10 m input when blurred back down, which limits made-up detail, but it can
still draw sharper shadows than the data supports. That is why its readings go through the same
hold-out test as everything else instead of being trusted.

Run after scripts/oil_tanks_multi_fetch.py (it needs data/oil_tanks/multi/tanks.npz and the cache).
Output: data/oil_tanks/multi/s2sr.csv.gz, same layout as s2.csv.gz.
"""
import concurrent.futures as cf
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import oil_tanks_multi_fetch as F  # noqa: E402

MODEL_URL = "https://huggingface.co/tacofoundation/sen2sr/resolve/main/SEN2SRLite/NonReference_RGBN_x4/mlm.json"
MODEL_DIR = F.CACHE / "model_sen2sr_rgbn"
SCALE = 4
MIN_TANK_CLEAR = 0.3  # only super-resolve scenes where at least this share of tanks is clear
SHARE = 0.5  # super-resolve a random half of those scenes (seeded), as asked, to keep CPU time sane


def load_model():
    import mlstac
    import torch
    if not (MODEL_DIR / "mlm.json").exists():
        mlstac.download(file=MODEL_URL, output_dir=str(MODEL_DIR))
    torch.set_num_threads(os.cpu_count() or 4)
    return mlstac.load(str(MODEL_DIR)).compiled_model(device="cpu").eval()


def super_resolve(model, x, need=None, win=128, pad=16):
    """x: (4, H, W) reflectance 0-1. Returns red band at 4x.

    The model only takes 128x128 inputs, so the image is cut into 128 windows that overlap by
    16 pixels each side, and only each window's middle 96x96 is kept (no seams).
    need: optional (H, W) bool mask; windows with no True pixel are skipped (left as plain upsampling).
    """
    import torch
    core = win - 2 * pad
    _, h, w = x.shape
    H, W = -(-h // core) * core, -(-w // core) * core
    xp = np.pad(x, ((0, 0), (pad, H - h + pad), (pad, W - w + pad)), mode="reflect")
    out = np.kron(xp[0, pad:pad + H, pad:pad + W], np.ones((SCALE, SCALE), np.float32))
    with torch.no_grad():
        for r in range(0, H, core):
            for c in range(0, W, core):
                if need is not None and not need[r:r + core, c:c + core].any():
                    continue
                y = model(torch.from_numpy(np.ascontiguousarray(xp[:, r:r + win, c:c + win]))[None].float())
                y = y.squeeze(0)[0].numpy()
                out[r * SCALE:(r + core) * SCALE, c * SCALE:(c + core) * SCALE] = \
                    y[pad * SCALE:(pad + core) * SCALE, pad * SCALE:(pad + core) * SCALE]
    return out[:h * SCALE, :w * SCALE]


def original_red(it, r0, r1, c0, c1):
    z = np.load(F.CACHE / "s2rgbn" / f"{it.id}.npz")
    off = 1000.0 if float(it.properties["s2:processing_baseline"]) >= 4.0 else 0.0
    return (z["B04"][r0:r1, c0:c1].astype(np.float32) - off) / 10000.0


def consistency(it, sr, lab, bad, r0, r1, c0, c1, ids):
    """Shrink the 2.5 m output back to 10 m and compare with the real 10 m image, tank by tank.

    Where the shrunk version differs from what the satellite actually recorded, the model has
    added or moved brightness: that is invented detail. Reported as relative error per tank.
    """
    orig = original_red(it, r0, r1, c0, c1)
    h, w = orig.shape
    down = sr[:h * SCALE, :w * SCALE].reshape(h, SCALE, w, SCALE).mean(axis=(1, 3))
    errs = []
    for i in ids:
        m = lab == i
        if bad[m].any():
            continue
        o = orig[m]
        errs.append(np.abs(down[m] - o).mean() / max(o.mean(), 1e-3))
    if not errs:
        return None
    e = np.array(errs)
    return {"id": it.id, "date": it.datetime.strftime("%Y%m%d"), "tanks": len(e),
            "median_rel_err": round(float(np.median(e)), 4), "p90_rel_err": round(float(np.quantile(e, 0.9)), 4),
            "share_tanks_over_10pct": round(float((e > 0.10).mean()), 4)}


def main():
    from scipy import ndimage as ndi
    os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
    R = __import__("rasterio").enums.Resampling
    t = np.load(F.OUT / "tanks.npz")
    lab = t["labels"].astype(int)
    rows_any, cols_any = np.where(lab > 0)
    r0, r1 = max(rows_any.min() - 8, 0), min(rows_any.max() + 9, lab.shape[0])
    c0, c1 = max(cols_any.min() - 8, 0), min(cols_any.max() + 9, lab.shape[1])
    lab = lab[r0:r1, c0:c1]
    ids = range(1, lab.max() + 1)
    guard = {i: ndi.binary_dilation(lab == i, iterations=3) for i in ids}

    s2 = [i for i in F.search("sentinel-2-l2a") if i.properties["eo:cloud_cover"] < 95]
    s2.sort(key=lambda i: (i.datetime.date(), i.properties["s2:nodata_pixel_percentage"]))
    s2 = list({i.datetime.date(): i for i in reversed(s2)}.values())
    keep = []
    for it in s2:
        p = F.CACHE / "s2" / f"{it.id}.npz"
        if not p.exists():
            continue
        bad = np.isin(np.load(p)["SCL"][r0:r1, c0:c1], F.S2_BAD)
        clear = np.mean([not bad[guard[i]].any() for i in ids])
        if clear >= MIN_TANK_CLEAR:
            keep.append((it, bad))
    rng = np.random.default_rng(7)
    keep = [k for k in keep if rng.random() < SHARE]
    print("scenes to super-resolve", len(keep))
    with cf.ThreadPoolExecutor(12) as ex:
        list(ex.map(lambda kb: F.cached("s2rgbn", kb[0], ["B04", "B03", "B02", "B08"], R.nearest), keep))

    model = load_model()
    srdir = F.CACHE / "s2sr"
    srdir.mkdir(parents=True, exist_ok=True)
    for n, (it, _) in enumerate(keep):
        out = srdir / f"{it.id}.npy"
        p = F.CACHE / "s2rgbn" / f"{it.id}.npz"
        if out.exists() or not p.exists():
            continue
        z = np.load(p)
        off = 1000.0 if float(it.properties["s2:processing_baseline"]) >= 4.0 else 0.0
        x = np.stack([(z[b][r0:r1, c0:c1].astype(np.float32) - off) / 10000.0 for b in ("B04", "B03", "B02", "B08")])
        np.save(out, super_resolve(model, np.clip(x, 0, 1), need=lab > 0).astype(np.float16))
        if n % 25 == 0:
            print("sr", n, len(keep), flush=True)

    # Tanks at 2.5 m: the 10 m tank masks blown up 4x; the shadow ring is one 10 m pixel = 4 fine pixels.
    big = np.kron(lab, np.ones((SCALE, SCALE), int))
    core = {i: big == i for i in ids}
    ring = {i: ndi.binary_dilation(core[i], iterations=SCALE) for i in ids}
    sun = {it.id: (90 - it.properties["s2:mean_solar_zenith"], it.properties["s2:mean_solar_azimuth"]) for it, _ in keep}
    summer = [it.id for it, bad in keep if sun[it.id][0] > 62 and bad.mean() < 0.005]
    median = np.median(np.stack([np.load(srdir / f"{s}.npy").astype(np.float32) for s in summer]), 0)
    ref = {i: median[core[i]].mean() for i in ids}
    rows, checks = [], []
    for it, bad in keep:
        f = srdir / f"{it.id}.npy"
        if not f.exists():
            continue
        b = np.load(f).astype(np.float32)
        r = {"id": it.id, "date": it.datetime.strftime("%Y%m%d"), "sun_el": round(sun[it.id][0], 3),
             "sun_az": round(sun[it.id][1], 2)}
        for i in ids:
            if bad[guard[i]].any():
                continue
            r[f"t{i}"] = round(float((b[ring[i]] < 0.45 * ref[i]).mean()), 4)
            r[f"m{i}"] = round(float(b[core[i]].mean() / ref[i]), 4)
        rows.append(r)
        checks.append(consistency(it, b, lab, bad, r0, r1, c0, c1, ids))
    pd.DataFrame(rows).to_csv(F.OUT / "s2sr.csv.gz", index=False)
    pd.DataFrame([c for c in checks if c]).to_csv(F.OUT / "s2sr_consistency.csv.gz", index=False)
    print("s2sr rows", len(rows), "summer scenes", len(summer))
    return 0


if __name__ == "__main__":
    sys.exit(main())
