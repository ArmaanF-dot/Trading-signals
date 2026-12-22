"""UK investment trusts: dated headlines of regulatory announcements from Investegate's public company pages, which stay
up after a trust delists. Covers every non-VCT trust in the snapshot history (including the ones that vanished), back to
START. Routine headlines (daily asset values, buybacks, holdings) are dropped. One request at a time with a pause;
resumable: trusts listed in rns_seen.csv are done. Writes data/trusts/rns.csv.gz."""
import html
import re
import time
from pathlib import Path

import pandas as pd
import requests

from edge.trusts.collect import OUT, UA, _append

START = pd.Timestamp("2022-06-01")
MAX_PAGES = 60
ROUTINE = re.compile(r"net asset value|\bNAVs?\b|own (?:shares|securities)|holding\(?s?\)? in compan|director/?|PDMR|total voting rights|"
                     r"voting rights|block ?listing|form 8|portfolio (?:update|holdings)|fact ?sheet|issue of equity|price monitoring", re.I)
ROW = re.compile(r"(\d{2} \w{3} \d{4}) (\d{2}:\d{2} [AP]M) (\S+) (.+)")


def parse(page: str) -> pd.DataFrame:
    out = []
    for tr in re.findall(r"<tr.*?</tr>", page, re.S):
        m = ROW.search(re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tr))))
        if m:
            link = re.search(r'href="([^"]*/announcement/[^"]+)"', tr)
            out.append({"when": pd.to_datetime(f"{m.group(1)} {m.group(2)}", format="%d %b %Y %I:%M %p"), "source": m.group(3),
                        "headline": m.group(4).strip(), "url": link.group(1) if link else ""})
    return pd.DataFrame(out, columns=["when", "source", "headline", "url"])


def fetch(epic: str) -> tuple[pd.DataFrame, int] | None:
    """Headlines since START and the number of pages read; None if a page could not be downloaded."""
    parts = []
    for n in range(1, MAX_PAGES + 1):
        url = f"https://www.investegate.co.uk/company/{epic}"
        for i in range(3):
            try:
                r = requests.get(url, params={"page": n} if n > 1 else None, headers=UA, timeout=40)
                if r.status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(10 * (i + 1))
        else:
            return None
        time.sleep(0.6)
        if "/company/" not in r.url:  # unknown code: the site sends you to its front page
            break
        d = parse(r.text)
        parts.append(d)
        if len(d) < 50 or d["when"].min() < START:
            break
    d = pd.concat(parts) if parts else parse("")
    return d[(d["when"] >= START) & ~d["headline"].str.contains(ROUTINE)], len(parts)


def epics() -> list[str]:
    d = pd.concat([pd.read_csv(OUT / f, dtype=str) for f in ("wayback.csv.gz", "daily.csv.gz")])
    vct = d["name"].fillna("").str.contains("VCT") | d["sector"].fillna("").str.contains("VCT")
    return sorted(e for e in d[~vct]["epic"].dropna().unique() if re.fullmatch(r"[A-Z0-9]{2,5}", e))


def main(budget_min: float = 150) -> None:
    start = time.monotonic()
    seen_path = OUT / "rns_seen.csv"
    done = set(pd.read_csv(seen_path, dtype=str)["epic"]) if seen_path.exists() else set()
    todo = [e for e in epics() if e not in done]
    print(f"{len(todo)} trusts to read", flush=True)
    for e in todo:
        if time.monotonic() - start > budget_min * 60:
            print("time budget reached")
            break
        got = fetch(e)
        if got is None:
            print(f"{e}: download failed", flush=True)
            continue
        d, pages = got
        if len(d):
            d.insert(0, "epic", e)
            _append(OUT / "rns.csv.gz", d, ["epic", "when", "headline"])
        _append(seen_path, pd.DataFrame([{"epic": e, "pages": pages, "kept": len(d)}]), ["epic"])
        print(f"{e}: {pages} pages, {len(d)} headlines kept", flush=True)


if __name__ == "__main__":
    main()
