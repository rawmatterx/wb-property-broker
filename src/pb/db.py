from __future__ import annotations

import sqlite3
from pathlib import Path

from pb.models import Listing

_LISTING_COLS = ",\n  ".join(
    f"{c} {'INTEGER PRIMARY KEY AUTOINCREMENT' if c == 'id' else ''}".strip()
    for c in Listing.column_names()
)

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS listings (
  {_LISTING_COLS},
  invalid_reason TEXT,
  project_key TEXT,
  extra_json TEXT
);
CREATE TABLE IF NOT EXISTS listing_urls (
  listing_id INTEGER, source TEXT, url TEXT, PRIMARY KEY (listing_id, url)
);
CREATE TABLE IF NOT EXISTS price_history (
  listing_id INTEGER, seen_on TEXT, price INTEGER
);
CREATE TABLE IF NOT EXISTS geo_cache (
  key TEXT PRIMARY KEY, json TEXT, fetched_on TEXT
);
CREATE TABLE IF NOT EXISTS locality_features (
  locality TEXT, feature TEXT, value REAL, as_of TEXT, PRIMARY KEY (locality, feature)
);
CREATE TABLE IF NOT EXISTS runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, started_on TEXT, notes_json TEXT
);
CREATE TABLE IF NOT EXISTS scores (
  run_id INTEGER, listing_id INTEGER, component TEXT, value REAL
);
CREATE TABLE IF NOT EXISTS results (
  run_id INTEGER, listing_id INTEGER, total REAL, grade TEXT,
  rejected_reason TEXT, notes_json TEXT
);
CREATE TABLE IF NOT EXISTS enrichment (
  listing_id INTEGER PRIMARY KEY, json TEXT, fetched_on TEXT
);
CREATE TABLE IF NOT EXISTS watchlist (
  listing_id INTEGER PRIMARY KEY, added_on TEXT
);
CREATE TABLE IF NOT EXISTS run_localities (
  run_id INTEGER, locality TEXT
);
"""


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn
