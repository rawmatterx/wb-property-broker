from __future__ import annotations

import json

from pb.bands import band_for, bands
import sqlite3
from pathlib import Path
from urllib.parse import quote_plus

from jinja2 import Environment, FileSystemLoader, select_autoescape

from pb.config import Config
from pb.scoring.weights import LABELS, WEIGHTS

TEMPLATES = Path(__file__).parent / "templates"
TYPE_ORDER = ["flat", "house", "plot", "commercial"]
TYPE_TITLES = {"flat": "Flats", "house": "Houses", "plot": "Plots", "commercial": "Shops & offices"}
BANGLARBHUMI = "https://banglarbhumi.gov.in"
LAND_CHECKLIST = ["Khatian number", "Plot number (dag)", "Land classification (bastu/homestead)",
                  "Owner name matches the seller", "Mutation done in the seller's name"]


def inr(v) -> str:
    if v is None:
        return "–"
    v = float(v)
    sign = "−" if v < 0 else ""
    a = abs(v)
    if a >= 1e7:
        return f"{sign}₹{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{sign}₹{a / 1e5:.1f} L"
    return f"{sign}₹{a:,.0f}"


def pct(v) -> str:
    return "–" if v is None else f"{v * 100:.1f}%"


def latest_run(conn: sqlite3.Connection) -> int | None:
    row = conn.execute("select max(id) from runs").fetchone()
    return row[0]


def _maps_link(cfg: Config, row, enr: dict) -> str:
    if enr.get("lat") is not None:
        q = f"{enr['lat']},{enr['lng']}"
    elif row["lat"] is not None:
        q = f"{row['lat']},{row['lng']}"
    else:
        q = ", ".join(x for x in (row["project"], row["locality"], "Kolkata") if x)
    return f"https://www.google.com/maps/search/?api=1&query={quote_plus(q)}"


def _load(conn, cfg: Config, run_id: int) -> list[dict]:
    rows = conn.execute("select r.total, r.grade, r.rejected_reason, r.notes_json, l.* from results r "
                        "join listings l on l.id = r.listing_id where r.run_id=? "
                        "order by r.total desc, l.price asc", (run_id,)).fetchall()
    comps: dict[int, dict] = {}
    for s in conn.execute("select listing_id, component, value from scores where run_id=?", (run_id,)):
        comps.setdefault(s[0], {})[s[1]] = s[2]
    out = []
    for r in rows:
        notes = json.loads(r["notes_json"] or "{}")
        extras = {"net_yield": None, "gross_yield": None, "rent": None, "cash_flow": None, "psf": None,
                  "psf_vs_median_pct": None, "emi": None, "loan_principal": None, "cost": {},
                  **notes.get("extras", {})}
        enr = extras.get("enrichment", {}) or {}
        urls = [u[0] for u in conn.execute("select url from listing_urls where listing_id=? order by source",
                                           (r["id"],))]
        weights = WEIGHTS[r["type"]]
        out.append({
            "id": r["id"], "type": r["type"], "title": r["title"] or f"{r['type'].title()} in {r['locality']}",
            "locality": r["locality"], "price": r["price"], "area": r["area_sqft"], "bhk": r["bhk"],
            "total": r["total"], "grade": r["grade"], "rejected": r["rejected_reason"],
            "why": notes.get("why", []), "risks": notes.get("risks", []), "x": extras,
            "components": [(LABELS[k], weights[k], comps.get(r["id"], {}).get(k)) for k in weights],
            "urls": urls, "maps": _maps_link(cfg, r, enr), "enr": enr,
            "possession": r["possession"], "rera": r["rera_no"], "road": r["road_width_ft"],
        })
    return out


def _env() -> Environment:
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html", "j2"]))
    env.filters["inr"] = inr
    env.filters["pct"] = pct
    return env


def render_report(conn: sqlite3.Connection, cfg: Config, run_id: int, out_dir: Path,
                  watch_changes: list | None = None) -> tuple[Path, Path]:
    run = conn.execute("select started_on, notes_json from runs where id=?", (run_id,)).fetchone()
    meta = json.loads(run["notes_json"] or "{}")
    items = _load(conn, cfg, run_id)
    cutoff = float(cfg.settings.get("min_score", 0) or 0)
    graded = [i for i in items if not i["rejected"]]
    ok = [i for i in graded if i["total"] > cutoff]  # only scores above the cutoff are shown
    below = len(graded) - len(ok)
    rejected = [i for i in items if i["rejected"]]
    by_type = {t: [i for i in ok if i["type"] == t] for t in TYPE_ORDER}
    band_tops = []
    for b in bands(cfg.settings):
        rows = [i for i in ok if band_for(i["price"], cfg.settings) == b.key]
        if rows:
            band_tops.append((b, rows[:5]))
    if watch_changes is None:
        try:
            from pb.watchlist import changes_for_report
            watch_changes = changes_for_report(conn, run_id)
        except ImportError:
            watch_changes = []
    ctx = dict(run_id=run_id, run_date=run["started_on"], notes=meta.get("notes", []),
               skipped_sites=meta.get("skipped_sites", []), top=ok[:5], by_type=by_type,
               type_titles=TYPE_TITLES, cards=ok, rejected=rejected, banglarbhumi=BANGLARBHUMI,
               checklist=LAND_CHECKLIST, band_labels=[b.label for b in bands(cfg.settings)],
               band_tops=band_tops, cutoff=cutoff, below_cutoff=below,
               localities=sorted({i["locality"] for i in items}), watch_changes=watch_changes)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = out_dir / "report.html"
    html.write_text(_env().get_template("report.html.j2").render(**ctx), encoding="utf-8")
    md = out_dir / "summary.md"
    md.write_text(_summary_md(ctx), encoding="utf-8")
    return html, md


def _md_row(n: int, i: dict) -> str:
    link = i["urls"][0] if i["urls"] else ""
    title = (i["title"] or "").replace("|", "/")
    return (f"| {n} | {i['grade']} | {i['total']:.0f} | {i['type']} | {title} | {i['locality']} | "
            f"{inr(i['price'])} | {pct(i['x'].get('net_yield'))} | {link} |")


def _summary_md(ctx: dict) -> str:
    lines = [f"# Property deals — {ctx['run_date']}", "",
             "| # | Grade | Score | Type | Title | Area | Price | Net yield | Link |",
             "|---|---|---|---|---|---|---|---|---|"]
    for n, i in enumerate(ctx["cards"][:10], 1):
        lines.append(_md_row(n, i))
    for b, rows in ctx["band_tops"]:
        lines += ["", f"## {b.label}", "", lines[2], lines[3]]
        lines += [_md_row(n, i) for n, i in enumerate(rows, 1)]
    if ctx["notes"] or ctx["skipped_sites"]:
        lines += ["", "**Notes:**"] + [f"- {n}" for n in ctx["notes"]]
        if ctx["skipped_sites"]:
            lines.append(f"- Sites skipped this run: {', '.join(ctx['skipped_sites'])}")
    if ctx["below_cutoff"]:
        lines += ["", f"{ctx['below_cutoff']} listing(s) scored {ctx['cutoff']:.0f} or less and are hidden "
                      "(below the cutoff; change min_score in settings.yaml)."]
    lines += ["", f"{len(ctx['rejected'])} listing(s) rejected — see the full report.",
              "", "Price-rise scores are an early estimate. Not financial advice.", ""]
    return "\n".join(lines)
