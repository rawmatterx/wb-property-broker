from datetime import date
from pathlib import Path

import pytest

from pb import watchlist
from pb.config import load_config
from pb.db import connect
from pb.ingest import ingest_records
from pb.report import render_report
from pb.scoring.total import score_all

ROOT = Path(__file__).resolve().parents[1]
D1, D2, D3 = date(2026, 12, 1), date(2026, 12, 8), date(2026, 12, 15)


@pytest.fixture
def env(tmp_path):
    cfg = load_config(ROOT)
    conn = connect(tmp_path / "pb.sqlite")
    return cfg, conn


def flat(url, price, locality="New Town"):
    return {"source": "t", "url": url, "type": "flat", "kind": "sale", "locality": locality,
            "title": f"Flat {url}", "bhk": 2, "price": price, "area": 850, "possession": "ready"}


def lid(conn, url):
    return conn.execute("select listing_id from listing_urls where url=?", (url,)).fetchone()[0]


def test_add_remove_items(env):
    cfg, conn = env
    ingest_records(conn, [flat("a", "45 L")], D1, cfg)
    watchlist.add(conn, lid(conn, "a"), D1)
    assert [r["title"] for r in watchlist.items(conn)] == ["Flat a"]
    watchlist.remove(conn, lid(conn, "a"))
    assert watchlist.items(conn) == []


def test_price_drop(env):
    cfg, conn = env
    ingest_records(conn, [flat("a", "45 L")], D1, cfg)
    watchlist.add(conn, lid(conn, "a"), D1)
    ingest_records(conn, [flat("a", "42 L")], D2, cfg)
    ch = watchlist.changes(conn, since=D1)
    assert [(c.kind, c.old, c.new) for c in ch] == [("price_drop", 4_500_000, 4_200_000)]


def test_unwatched_listing_ignored(env):
    cfg, conn = env
    ingest_records(conn, [flat("a", "45 L")], D1, cfg)
    ingest_records(conn, [flat("a", "50 L")], D2, cfg)
    assert watchlist.changes(conn, since=D1) == []


def test_delisted_after_two_runs(env):
    cfg, conn = env
    ingest_records(conn, [flat("a", "45 L"), flat("b", "40 L")], D1, cfg)
    watchlist.add(conn, lid(conn, "a"), D1)
    score_all(conn, cfg, D1, None)
    ingest_records(conn, [flat("b", "40 L")], D2, cfg)
    score_all(conn, cfg, D2, None)
    assert watchlist.changes(conn, since=D1) == []          # missed only one run
    ingest_records(conn, [flat("b", "40 L")], D3, cfg)
    score_all(conn, cfg, D3, None)
    assert [c.kind for c in watchlist.changes(conn, since=D1)] == ["delisted"]


def test_report_shows_changes_first(env, tmp_path):
    cfg, conn = env
    ingest_records(conn, [flat("a", "45 L")], D1, cfg)
    watchlist.add(conn, lid(conn, "a"), D1)
    score_all(conn, cfg, D1, None)
    ingest_records(conn, [flat("a", "42 L")], D2, cfg)
    rid = score_all(conn, cfg, D2, None)
    html, _ = render_report(conn, cfg, rid, tmp_path / "out")
    text = html.read_text()
    assert 'id="watchlist-changes"' in text
    assert text.index('id="watchlist-changes"') < text.index('id="top-picks"')
    assert "price drop" in text
