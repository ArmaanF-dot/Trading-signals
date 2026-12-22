"""UK director dealings from public regulatory announcements (Investegate's dated archive, which keeps delisted
companies). Reads each day's headline list, opens the director/PDMR notices and pulls the standard notification form
(in use since July 2016): who, role, nature of the deal, shares, date, place. Only the parsed fields are kept, not the
announcement text. One request at a time with a pause. Months are read in a fixed shuffled order, so a part-finished
collection is still a fair sample of months. Resumable: finished days are listed in days_seen.csv.
Writes data/dealings/deals.csv.gz."""
import html
import random
import re
import time
from pathlib import Path

import pandas as pd
import requests

OUT = Path("data/dealings")
UA = {"User-Agent": "Mozilla/5.0 (research script)"}
BASE = "https://www.investegate.co.uk/today-announcements/"
FIRST, LAST = "2016-07", "2026-11"
HEAD = re.compile(r"director|pdmr|dealing|managerial|transactions? (?:by|in)|persons? discharging", re.I)
SKIP = re.compile(r"directorate|director declaration|director appoint|appointment|board change|change of director|"
                  r"own shares|resignation|retire", re.I)
ROW = re.compile(r"(\d{2} \w{3} \d{4}) (\d{2}:\d{2} [AP]M) (.*)")
NOT_BUY = re.compile(r"dividend|drip|re-?invest|incentive|\bsip\b|partnership|matching|award|grant|vest|exercis|option|"
                     r"ltip|bonus|scrip|transfer|gift|salary|\bfees?\b|in lieu|\bplan\b|scheme|save as you earn|sharesave|"
                     r"conditional|deferred|nil[- ]cost|placing|subscri|open offer|rights issue|fundrais|conversion|"
                     r"\bnew\b|\btax|sspp|purchase plan|bed and|benefit trust|\bEBT\b|nil consideration|rights", re.I)
BUY = re.compile(r"purchas|acqui|bought|\bbuy", re.I)
SELL = re.compile(r"\bsale\b|\bsold\b|dispos|\bsell", re.I)
NUM = re.compile(r"(£|GBP|GBX|€|\$|USD|EUR|\bR|p)?\s*(\d[\d,]*(?:\.\d+)?)\s*(pence|p\b|GBX|GBP)?", re.I)


def text_of(page: str) -> str:
    page = re.sub(r"<(script|style).*?</\1>", " ", page, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def get(url: str, params: dict | None = None) -> str | None:
    for i in range(3):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=40)
            if r.status_code == 200:
                time.sleep(0.6)
                return r.text
            if r.status_code == 404:
                return ""
        except requests.RequestException:
            pass
        time.sleep(10 * (i + 1))
    return None


def day_rows(page: str) -> list[dict]:
    """Director-dealing rows in one day's headline list."""
    out = []
    for tr in re.findall(r"<tr.*?</tr>", page, re.S):
        link = re.search(r'href="([^"]*/announcement/[^"]+)"[^>]*>(.*?)</a>', tr, re.S)
        epic = re.search(r'href="[^"]*/company/([^"]+)"', tr)
        m = ROW.search(text_of(tr))
        if not (link and epic and m):
            continue
        headline = text_of(link.group(2)).strip()
        if HEAD.search(headline) and not SKIP.search(headline):
            name = re.search(r'/company/[^"]+">([^<]+)</a>', tr)
            out.append({"when": pd.to_datetime(f"{m.group(1)} {m.group(2)}", format="%d %b %Y %I:%M %p"),
                        "epic": epic.group(1), "company": html.unescape(name.group(1)).strip() if name else "",
                        "headline": headline, "url": link.group(1)})
    return out


def _between(s: str, a: str, b: str) -> str:
    m = re.search(a + r"(.*?)(?:" + b + r"|$)", s, re.I | re.S)
    return m.group(1).strip(" :-.") if m else ""


def _last(pattern: str, s: str) -> str:
    m = re.findall(pattern, s, re.I | re.S)
    return m[-1].strip(" :-.") if m else ""


def volume(seg: str) -> float:
    """Total shares in a 'Price(s) and volume(s)' block. Prices carry a currency mark or decimals; volumes do not.
    A bare whole-number price is counted as shares, which is a small error next to the size of a deal."""
    parts = re.split(r"d[\).]\s*Aggregat", seg, maxsplit=1, flags=re.I)
    for i, part in enumerate(parts):
        vols = []
        for cur, num, unit in NUM.findall(part):
            v = float(num.replace(",", ""))
            if cur or unit or ("." in num) or v < 1:
                continue
            vols.append(v)
        if vols:
            return sum(vols) if i == 0 else max(vols)
    return 0.0


def kind(nature: str) -> str:
    if BUY.search(nature) and not NOT_BUY.search(nature) and not SELL.search(nature):
        return "buy"
    if SELL.search(nature) and not BUY.search(nature) and not NOT_BUY.search(nature):
        return "sell"
    return "other"


NATURE = re.compile(r"Nature of the transactions?", re.I)


def parse_notice(page: str) -> list[dict]:
    """One record per 'Nature of the transaction' entry of the standard notification form; empty for free text."""
    t = text_of(page)
    marks = [m for m in NATURE.finditer(t)]
    out = []
    for i, m in enumerate(marks):
        before = t[: m.start()]
        after = t[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(t)]
        nature = _between(after, r"", r"c[\).]\s*(?:Price|Currency)|Price\(s\) and vol")
        seg = _between(after, r"c[\).]\s*Price(?:\(s\))?(?: and volume(?:\(s\))?)?", r"e[\).]\s*Date of")
        isin = re.findall(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b", before[-600:]) or re.findall(r"\b([A-Z]{2}[A-Z0-9]{9}\d)\b", before)
        out.append({"person": _last(r"a\)\s*Name (.{2,80}?) 2\.?\s*Reaso", before),
                    "role": _last(r"Position\s*/?\s*status (.{2,90}?) b[\).]\s*Initial", before),
                    "isin": isin[-1] if isin else "", "nature": nature[:160], "kind": kind(nature),
                    "shares": volume(seg), "prices": re.split(r"d[\).]\s*Aggregat", seg, flags=re.I)[0][:80],
                    "deal_date": _between(after, r"Date of the transactions?", r"f[\).]\s*Place")[:40],
                    "place": _between(after, r"Place of the transactions?", r"\d\.?\s*Details of|g[\).]|Enquir|AI Summary|This information|For further|$")[:50]})
    return out


def months() -> list[str]:
    m = [str(p) for p in pd.period_range(FIRST, LAST, freq="M")]
    random.Random(7).shuffle(m)
    return m


def _append(path: Path, new: pd.DataFrame) -> None:
    old = pd.read_csv(path, dtype=str) if path.exists() else pd.DataFrame()
    pd.concat([old, new.astype(str)]).to_csv(path, index=False)


def main(budget_min: float = 320) -> None:
    start = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    seen_path = OUT / "days_seen.csv"
    done = set(pd.read_csv(seen_path, dtype=str)["day"]) if seen_path.exists() else set()
    (OUT / "more_to_do").unlink(missing_ok=True)
    for month in months():
        days = [d.strftime("%Y-%m-%d") for d in pd.bdate_range(month + "-01", pd.Period(month).end_time.normalize())]
        todo = [d for d in days if d not in done]
        if not todo:
            continue
        deals, seen = [], []
        for day in todo:
            if time.monotonic() - start > budget_min * 60:
                break
            rows, n, ok = [], 1, True
            while True:
                page = get(BASE + day, {"perPage": 500, "page": n})
                if page is None:
                    ok = False
                    break
                rows += day_rows(page)
                if len(re.findall(r"announcement-link", page)) < 500:
                    break
                n += 1
            if not ok:
                print(f"{day}: list failed", flush=True)
                continue
            got = bad = 0
            for r in rows:
                page = get(r["url"])
                if page is None:
                    bad += 1
                    continue
                for rec in parse_notice(page):
                    deals.append({**r, **rec})
                    got += 1
            if bad > len(rows) / 4:
                print(f"{day}: {bad} notices failed, will retry", flush=True)
                deals = [d for d in deals if d["when"].strftime("%Y-%m-%d") != day]
                continue
            seen.append({"day": day, "notices": len(rows), "deals": got, "failed": bad})
            print(f"{day}: {len(rows)} notices, {got} deals", flush=True)
        if deals:
            _append(OUT / "deals.csv.gz", pd.DataFrame(deals))
        if seen:
            _append(seen_path, pd.DataFrame(seen))
        if time.monotonic() - start > budget_min * 60:
            print("time budget reached")
            (OUT / "more_to_do").touch()
            break


if __name__ == "__main__":
    main()
