from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import typer
from dotenv import load_dotenv

from pb.config import load_config
from pb.db import connect

ROOT = Path(os.environ.get("PB_ROOT", Path(__file__).resolve().parents[2]))
app = typer.Typer(help="WB Property Broker: score and rank Kolkata property listings.",
                  no_args_is_help=True)
watch_app = typer.Typer(help="Manage the watchlist.")
app.add_typer(watch_app, name="watch")


def _ctx():
    load_dotenv(ROOT / ".env")
    cfg = load_config(ROOT)
    conn = connect(ROOT / "data" / "pb.sqlite")
    return cfg, conn


@app.command()
def ingest(files: list[Path]):
    """Load listing JSON files written by Claude into the database."""
    from pb.ingest import ingest_file
    cfg, conn = _ctx()
    for f in files:
        s = ingest_file(conn, f, date.today(), cfg)
        typer.echo(f"{f.name}: added {s.added}, updated {s.updated}, "
                   f"merged {s.merged}, invalid {s.invalid}")


@app.command()
def enrich():
    """Add transit and nearby-place data from Google Maps (cached)."""
    from pb.maps import enrich_all, client_from_env
    cfg, conn = _ctx()
    s = enrich_all(conn, cfg, client_from_env(conn))
    typer.echo(f"enriched {s.done}, skipped {s.skipped}, failed {s.failed}")
    if s.message:
        typer.echo(s.message)


@app.command()
def satellite(force: bool = False):
    """Refresh per-locality built-up growth and flood data from Earth Engine."""
    from pb.satellite import refresh_localities, adapter_from_env
    cfg, conn = _ctx()
    notes: list[str] = []
    done = refresh_localities(conn, cfg, date.today(), adapter_from_env(), force=force, notes=notes)
    typer.echo(f"refreshed {len(done)} localities: {', '.join(done) or '-'}")
    for n in notes:
        typer.echo(n)


@app.command()
def score(localities: list[str] = typer.Option(None, "--area")):
    """Score every valid sale listing and save a run."""
    from pb.scoring.total import score_all
    cfg, conn = _ctx()
    run_id = score_all(conn, cfg, date.today(), localities or None)
    typer.echo(f"run {run_id} scored")


@app.command()
def report(run_id: int = typer.Option(None, "--run")):
    """Render report.html and summary.md for a run (latest by default)."""
    from pb.report import render_report, latest_run
    cfg, conn = _ctx()
    rid = run_id or latest_run(conn)
    html, md = render_report(conn, cfg, rid, ROOT / "reports" / date.today().isoformat())
    typer.echo(f"{html}\n{md}")


@app.command()
def run(offline: bool = False, skipped_sites: str = typer.Option("", help="comma list")):
    """enrich -> satellite -> score -> report. --offline skips Maps and Earth Engine."""
    from pb.maps import enrich_all, client_from_env
    from pb.satellite import refresh_localities, adapter_from_env
    from pb.scoring.total import score_all
    from pb.report import render_report
    cfg, conn = _ctx()
    notes = []
    if offline:
        notes.append("Offline run: transit and satellite data from cache or neutral values.")
    else:
        s = enrich_all(conn, cfg, client_from_env(conn))
        if s.message:
            notes.append(s.message)
        refresh_localities(conn, cfg, date.today(), adapter_from_env(), notes=notes)
    sites = [x.strip() for x in skipped_sites.split(",") if x.strip()]
    rid = score_all(conn, cfg, date.today(), None, notes=notes, skipped_sites=sites)
    html, md = render_report(conn, cfg, rid, ROOT / "reports" / date.today().isoformat())
    for n in notes:
        typer.echo(n)
    typer.echo(f"{html}\n{md}")


@watch_app.command("add")
def watch_add(listing_id: int):
    from pb import watchlist
    _, conn = _ctx()
    watchlist.add(conn, listing_id, date.today())
    typer.echo(f"watching {listing_id}")


@watch_app.command("remove")
def watch_remove(listing_id: int):
    from pb import watchlist
    _, conn = _ctx()
    watchlist.remove(conn, listing_id)
    typer.echo(f"removed {listing_id}")


@watch_app.command("list")
def watch_list():
    from pb import watchlist
    _, conn = _ctx()
    for row in watchlist.items(conn):
        typer.echo(f"{row['listing_id']}  {row['title']}  ₹{row['price']:,}")
