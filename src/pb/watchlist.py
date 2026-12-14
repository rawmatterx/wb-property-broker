"""Watched listings: price changes and listings that have disappeared from the sites."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date

DELISTED_AFTER_RUNS = 2


@dataclass
class Change:
    listing_id: int
    title: str
    kind: str  # "price_drop" | "price_rise" | "delisted"
    old: int | None
    new: int | None


def add(conn: sqlite3.Connection, listing_id: int, today: date | None = None) -> None:
    if not conn.execute("select 1 from listings where id=?", (listing_id,)).fetchone():
        raise ValueError(f"no listing with id {listing_id}")
    conn.execute("insert or ignore into watchlist values (?,?)", (listing_id, (today or date.today()).isoformat()))
    conn.commit()


def remove(conn: sqlite3.Connection, listing_id: int) -> None:
    conn.execute("delete from watchlist where listing_id=?", (listing_id,))
    conn.commit()


def items(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("select w.listing_id, l.title, l.price, l.locality, l.last_seen from watchlist w "
                        "join listings l on l.id = w.listing_id order by w.added_on").fetchall()


def _runs_missed(conn, locality: str, last_seen: str) -> int:
    return conn.execute("select count(distinct r.id) from runs r join run_localities rl on rl.run_id = r.id "
                        "where rl.locality=? and r.started_on > ?", (locality, last_seen)).fetchone()[0]


def changes(conn: sqlite3.Connection, since: date) -> list[Change]:
    out: list[Change] = []
    s = since.isoformat()
    for w in items(conn):
        lid, title = w["listing_id"], w["title"] or f"Listing {w['listing_id']}"
        if _runs_missed(conn, w["locality"], w["last_seen"]) >= DELISTED_AFTER_RUNS:
            out.append(Change(lid, title, "delisted", w["price"], None))
            continue
        before = conn.execute("select price from price_history where listing_id=? and seen_on<=? "
                              "order by seen_on desc, rowid desc limit 1", (lid, s)).fetchone()
        if before and w["price"] and before[0] != w["price"]:
            kind = "price_drop" if w["price"] < before[0] else "price_rise"
            out.append(Change(lid, title, kind, before[0], w["price"]))
    return out


def changes_for_report(conn: sqlite3.Connection, run_id: int) -> list[Change]:
    """Changes since the run before this one (or since each listing was added)."""
    prev = conn.execute("select started_on from runs where id < ? order by id desc limit 1", (run_id,)).fetchone()
    since = date.fromisoformat(prev[0]) if prev else date.min
    return changes(conn, since)
