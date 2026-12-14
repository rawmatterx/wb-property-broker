import re
from datetime import date
from pathlib import Path

import pytest

from pb.config import load_config
from pb.db import connect
from pb.ingest import ingest_records
from pb.report import latest_run, render_report
from pb.scoring.total import score_all

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 14)


@pytest.fixture
def run(tmp_path):
    cfg = load_config(ROOT)
    cfg.settings = {**cfg.settings, "min_score": 0, "budget_bands": [
        {"key": "upto40", "label": "Up to ₹40 L", "max": 4_000_000},
        {"key": "41to80", "label": "₹41–80 L", "max": 8_000_000},
        {"key": "81to120", "label": "₹81 L–1.2 Cr", "max": 12_000_000}]}
    conn = connect(tmp_path / "pb.sqlite")
    recs = []
    for i in range(7):
        recs.append({"source": "99acres", "url": f"https://x/f{i}", "type": "flat", "kind": "sale",
                     "locality": "New Town", "title": f"Flat {i}", "bhk": 2, "price": 3_000_000 + i * 200_000,
                     "area": 800, "possession": "ready"})
    recs += [
        {"source": "housing", "url": "https://x/p1", "type": "plot", "kind": "sale", "locality": "Rajpur",
         "title": "Plot A", "price": "24 L", "area": 3, "area_unit": "katha", "road_width_ft": 16, "land_type": "bastu"},
        {"source": "housing", "url": "https://x/s1", "type": "commercial", "kind": "sale", "locality": "Dum Dum",
         "title": "Shop B", "subtype": "shop", "price": "30 L", "area": 250, "frontage": True},
        {"source": "magicbricks", "url": "https://x/bad", "type": "flat", "kind": "sale", "locality": "Behala",
         "title": "Bad flat", "bhk": 2, "price": "40 L", "area": 900, "possession": "under construction"},
    ]
    recs += [{"source": "nobroker", "url": f"https://x/r{i}", "type": "flat", "kind": "rent", "locality": "New Town",
              "bhk": 2, "price": 18_000 + 700 * i, "area": 800} for i in range(3)]
    recs.append({"source": "99acres", "url": "https://x/big", "type": "flat", "kind": "sale", "locality": "New Town",
                 "title": "Big flat", "bhk": 3, "price": "95 L", "area": 1400, "possession": "ready"})
    ingest_records(conn, recs, TODAY, cfg)
    rid = score_all(conn, cfg, TODAY, None, notes=["Offline run"], skipped_sites=["squareyards"])
    html, md = render_report(conn, cfg, rid, tmp_path / "out")
    return conn, rid, html.read_text(), md.read_text()


def test_latest_run(run):
    conn, rid, *_ = run
    assert latest_run(conn) == rid


def test_top_picks_five_in_score_order(run):
    _, _, html, _ = run
    top = html.split('id="top-picks"')[1].split("</table>")[0]
    scores = [float(s) for s in re.findall(r'data-score="([\d.]+)"', top)]
    assert len(scores) == 5 and scores == sorted(scores, reverse=True)


def test_table_per_type(run):
    _, _, html, _ = run
    for t in ("flat", "plot", "commercial"):
        assert f'id="table-{t}"' in html
    assert 'id="table-house"' not in html


def test_cards_have_required_parts(run):
    _, _, html, _ = run
    card = html.split('class="card"')[1]
    for part in ("grade", "Why", "Risks", "Total cost", "EMI", "https://x/", "google.com/maps"):
        assert part in card, part


def test_plot_card_land_record_checklist(run):
    _, _, html, _ = run
    plot = html.split('data-type="plot"')[1].split('class="card"')[0]
    assert "banglarbhumi.gov.in" in plot
    for item in ("khatian", "plot number", "land classification", "owner name"):
        assert item in plot.lower()
    assert "Capital gain only, no rental income" in plot


def test_rejected_section(run):
    _, _, html, _ = run
    rej = html.split('id="rejected"')[1]
    assert "<details" in html.split('id="rejected"')[0][-200:] or "<summary" in rej
    assert "Bad flat" in rej and "WBRERA" in rej


def test_footer(run):
    _, _, html, _ = run
    foot = html.split("<footer")[1]
    for part in ("Not financial advice", "early estimate", "2026-12-14", "squareyards", "Offline run"):
        assert part in foot, part


def test_summary_md(run):
    _, _, _, md = run
    overall = md.split("\n## ")[0]
    rows = [l for l in overall.splitlines() if l.startswith("| ") and not l.startswith("| #") and "---" not in l]
    assert 1 <= len(rows) <= 10
    assert "Not financial advice" in md


def test_plot_only_run_renders(tmp_path):
    cfg = load_config(ROOT)
    conn = connect(tmp_path / "pb.sqlite")
    ingest_records(conn, [{"source": "h", "url": "https://x/p", "type": "plot", "kind": "sale",
                           "locality": "Rajpur", "price": "24 L", "area": 3, "area_unit": "katha",
                           "road_width_ft": 16, "land_type": "bastu"}], TODAY, cfg)
    cfg.settings = {**cfg.settings, "min_score": 0}  # layout test: show the plot whatever it scores
    rid = score_all(conn, cfg, TODAY, None)
    html, md = render_report(conn, cfg, rid, tmp_path / "out")
    text = html.read_text()
    assert 'id="table-plot"' in text and ">16<" in text


def test_budget_band_tables(run):
    _, _, html, md = run
    for key in ("upto40", "41to80", "81to120"):
        assert f'id="band-{key}"' in html
    sec80 = html.split('id="band-41to80"')[1].split("</table>")[0]
    assert "Flat 6" in sec80 and "Flat 0" not in sec80   # 42 L lands in the middle band
    sec = html.split('id="band-81to120"')[1].split("</table>")[0]
    assert "Big flat" in sec and "Flat 0" not in sec
    sec40 = html.split('id="band-upto40"')[1].split("</table>")[0]
    assert "Big flat" not in sec40
    assert "## Up to ₹40 L" in md and "## ₹81 L–1.2 Cr" in md
    assert "Budgets: Up to ₹40 L · ₹41–80 L · ₹81 L–1.2 Cr" in html


def test_tables_scroll_on_narrow_screens(run):
    _, _, html, _ = run
    m = re.search(r"@media \(max-width: ?760px\) \{([^}]*\})", html)
    assert m and "overflow-x:auto" in m.group(1).replace(" ", "")


def test_summary_md_carries_run_notes(run):
    _, _, _, md = run
    assert "Offline run" in md
    assert "squareyards" in md


def test_cli_prints_why_enrich_and_satellite_did_nothing(tmp_path, monkeypatch):
    import shutil
    from typer.testing import CliRunner
    import pb.cli as cli
    shutil.copytree(ROOT / "config", tmp_path / "config")
    (tmp_path / "data").mkdir()
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    monkeypatch.delenv("EE_PROJECT", raising=False)
    r = CliRunner()
    assert "GOOGLE_MAPS_API_KEY not set" in r.invoke(cli.app, ["enrich"]).output
    assert "Earth Engine" in r.invoke(cli.app, ["satellite"]).output


def test_min_score_cutoff_hides_low_scores(tmp_path):
    cfg = load_config(ROOT)
    conn = connect(tmp_path / "pb.sqlite")
    recs = [{"source": "s", "url": f"https://x/f{i}", "type": "flat", "kind": "sale", "locality": "New Town",
             "title": f"Flat {i}", "bhk": 2, "price": 3_000_000 + i * 200_000, "area": 800, "possession": "ready"}
            for i in range(5)]
    ingest_records(conn, recs, TODAY, cfg)
    rid = score_all(conn, cfg, TODAY, None)
    totals = [r[0] for r in conn.execute("select total from results where run_id=? and rejected_reason is null", (rid,))]
    cfg.settings = {**cfg.settings, "min_score": sorted(totals)[2]}  # cut off the bottom three
    html, md = render_report(conn, cfg, rid, tmp_path / "out")
    text = md.read_text()
    shown = [l for l in text.split("\n## ")[0].splitlines() if l.startswith("| ") and not l.startswith("| #") and "---" not in l]
    assert len(shown) == 2
    assert "3 listing(s) scored" in text and "below the cutoff" in text


def test_kpi_tiles_summarise_the_run(run):
    conn, rid, html, _ = run
    kpis = html.split('id="kpis"')[1].split("</section>")[0]
    shown = conn.execute("select count(*) from results where run_id=? and rejected_reason is null", (rid,)).fetchone()[0]
    best = conn.execute("select max(total) from results where run_id=? and rejected_reason is null", (rid,)).fetchone()[0]
    for label in ("Listings", "Best deal", "Best net yield", "Rejected"):
        assert label in kpis, label
    assert f'data-kpi="shown">{shown}<' in kpis
    assert f'data-kpi="best">{best:.0f}<' in kpis
