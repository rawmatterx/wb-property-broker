from pb.db import connect

TABLES = {"listings", "listing_urls", "price_history", "geo_cache", "locality_features",
          "runs", "scores", "results", "watchlist"}


def test_schema_idempotent(tmp_path):
    p = tmp_path / "pb.sqlite"
    connect(p).close()
    conn = connect(p)
    names = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
    assert TABLES <= names
