import gzip
from datetime import date

from edge import datamap


def test_file_stats_counts_rows_and_recent_days(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("date,v\n2026-11-01,1\n2026-11-28,2\n2026-11-28,3\n")
    rows, newest, per_day = datamap.file_stats(p, "date", date(2026, 11, 20))
    assert rows == 3 and newest == "2026-11-28" and per_day == {"2026-11-28": 2}


def test_file_stats_uses_filename_date_and_gzip(tmp_path):
    p = tmp_path / "2026-11-27.csv"
    p.write_text("issuer,pct\nA,1\nB,2\n")
    rows, newest, per_day = datamap.file_stats(p, None, date(2026, 11, 1))
    assert (rows, newest, per_day["2026-11-27"]) == (2, "2026-11-27", 2)
    g = tmp_path / "e.csv.gz"
    with gzip.open(g, "wt") as fh:
        fh.write("cik,filed\n1,2025-01-02\n")
    assert datamap.file_stats(g, "filed", date(2026, 1, 1))[:2] == (1, "2025-01-02")


def test_verdict_reads_inline_and_heading_forms(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\n**Verdict:** NO EDGE: nothing.\n")
    (tmp_path / "b.md").write_text("# B\n\n## Verdict\n\nno edge after costs.\n")
    assert datamap.verdict("a.md", tmp_path) == "NO EDGE: nothing."
    assert datamap.verdict("b.md", tmp_path) == "No edge after costs."
    assert datamap.verdict("missing.md", tmp_path) is None


def test_build_links_every_model_to_known_nodes(tmp_path):
    d = datamap.build(root=tmp_path, today=date(2026, 11, 29))
    ids = {c["id"] for c in d["collections"]} | {m["id"] for m in d["models"]} | {o["id"] for o in d["outputs"]}
    assert all(l["from"] in ids and l["to"] in ids for l in d["links"])
    form4 = next(c for c in d["collections"] if c["id"] == "form4")
    assert form4["rows"] == 0 and len(form4["daily"]) == datamap.DAYS and form4["stored"] is True
    assert {m["status"] for m in d["models"]} <= {"live", "tracking", "retired"}
