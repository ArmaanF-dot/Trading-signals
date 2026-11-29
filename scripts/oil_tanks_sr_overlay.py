"""Pictures for the super-resolution experiment: original vs upscaled tanks, with invented detail marked.

Run after scripts/oil_tanks_sr.py. Writes PNGs to OIL_TANK_PICS (default reports/oil_tank_pics, not
committed). Each picture, for one scene and a patch of the tank farm:
  1. what Sentinel-2 recorded (10 m pixels, shown blocky on purpose),
  2. the upscaled 2.5 m version,
  3. overlay: the plain smooth enlargement of the original in grey, with red where the upscaler made
     it brighter and cyan where it made it darker, i.e. what the model added,
  4. invented-detail check: the upscaled image shrunk back to 10 m minus the original. Anything
     not near zero is detail that disagrees with what the satellite actually saw. Tank outlines in yellow.
"""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import oil_tanks_multi_fetch as F  # noqa: E402
import oil_tanks_sr as S  # noqa: E402

PICS = Path(os.environ.get("OIL_TANK_PICS", "reports/oil_tank_pics"))
PATCH = 96  # 10 m pixels, about 1 km square


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy import ndimage as ndi
    PICS.mkdir(parents=True, exist_ok=True)
    lab_full = np.load(F.OUT / "tanks.npz")["labels"].astype(int)
    rr, cc = np.where(lab_full > 0)
    r0, r1 = max(rr.min() - 8, 0), min(rr.max() + 9, lab_full.shape[0])
    c0, c1 = max(cc.min() - 8, 0), min(cc.max() + 9, lab_full.shape[1])
    lab = lab_full[r0:r1, c0:c1]
    # densest patch of tanks
    dens = ndi.uniform_filter((lab > 0).astype(float), PATCH)
    pr, pc = np.unravel_index(np.argmax(dens), dens.shape)
    pr, pc = max(pr - PATCH // 2, 0), max(pc - PATCH // 2, 0)
    cons = pd.read_csv(F.OUT / "s2sr_consistency.csv.gz", dtype={"date": str})
    rows = pd.read_csv(F.OUT / "s2sr.csv.gz", dtype={"date": str})[["id", "date", "sun_el"]]
    cons = cons.merge(rows, on=["id", "date"]).sort_values("tanks", ascending=False)
    picks = [cons[cons.sun_el > 60].iloc[0], cons[cons.sun_el < 35].iloc[0],
             cons.sort_values("median_rel_err").iloc[-1]]
    items = {i.id: i for i in F.search("sentinel-2-l2a") if i.id in set(p["id"] for p in picks)}
    edge = ndi.binary_dilation(lab > 0) & ~(lab > 0)
    out = []
    for p in picks:
        it = items[p["id"]]
        orig = S.original_red(it, r0, r1, c0, c1)
        sr = np.load(F.CACHE / "s2sr" / f"{it.id}.npy").astype(np.float32)
        o = orig[pr:pr + PATCH, pc:pc + PATCH]
        s = sr[pr * 4:(pr + PATCH) * 4, pc * 4:(pc + PATCH) * 4]
        smooth = ndi.zoom(o, 4, order=3)
        down = s.reshape(PATCH, 4, PATCH, 4).mean(axis=(1, 3))
        lo, hi = np.percentile(o, [2, 99.5])
        g = lambda a: np.clip((a - lo) / (hi - lo), 0, 1)
        diff = s - smooth
        k = np.clip(diff / (0.25 * (hi - lo)), -1, 1)
        base = np.dstack([g(smooth)] * 3) * 0.7
        ov = base.copy()
        ov[..., 0] = np.clip(ov[..., 0] + np.clip(k, 0, 1), 0, 1)
        ov[..., 1] = np.clip(ov[..., 1] + np.clip(-k, 0, 1), 0, 1)
        ov[..., 2] = np.clip(ov[..., 2] + np.clip(-k, 0, 1), 0, 1)
        fig, ax = plt.subplots(1, 4, figsize=(20, 5.6), dpi=110)
        ax[0].imshow(g(o), cmap="gray", interpolation="nearest"); ax[0].set_title("Sentinel-2 as recorded (10 m)")
        ax[1].imshow(g(s), cmap="gray", interpolation="nearest"); ax[1].set_title("Upscaled by SEN2SRLite (2.5 m)")
        ax[2].imshow(ov, interpolation="nearest"); ax[2].set_title("Added by the model: red brighter, cyan darker")
        rel = (down - o) / max(np.median(o), 1e-3)
        im = ax[3].imshow(rel, cmap="RdBu_r", vmin=-0.3, vmax=0.3, interpolation="nearest")
        ax[3].contour(edge[pr:pr + PATCH, pc:pc + PATCH], levels=[0.5], colors="yellow", linewidths=0.6)
        ax[3].set_title("Shrunk back to 10 m minus original")
        fig.colorbar(im, ax=ax[3], fraction=0.046, label="relative difference")
        for a in ax:
            a.set_xticks([]); a.set_yticks([])
        fig.suptitle(f"Cushing tank farm, {it.datetime:%d %b %Y}, sun {p['sun_el']:.0f} deg up. "
                     f"Median tank mismatch {100 * p['median_rel_err']:.1f}%, "
                     f"{100 * p['share_tanks_over_10pct']:.0f}% of tanks off by over 10%", fontsize=12)
        fig.tight_layout()
        f = PICS / f"sr_overlay_{it.datetime:%Y%m%d}.png"
        fig.savefig(f)
        plt.close(fig)
        out.append(f)
        print(f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
