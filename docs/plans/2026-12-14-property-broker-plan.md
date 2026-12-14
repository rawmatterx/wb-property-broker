# WB Property Broker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A personal Claude skill plus a local Python toolkit (`pb`) that turns listings Claude reads in the browser into a scored, graded, ranked report of flats, houses, plots and small commercial units in Kolkata and its suburbs.

**Architecture:** Claude (driven by `SKILL.md`) browses listing sites and writes extracted listings as JSON. The `pb` CLI ingests them into SQLite, enriches them with Google Maps (cached) and Earth Engine satellite features (per locality, 90-day refresh), scores them with fixed pure functions, and renders `report.html` + `summary.md`.

**Tech Stack:** Python 3.12, `uv`, `typer` (CLI), `requests`, `earthengine-api`, `pyyaml`, `jinja2`, `sqlite3`, `pytest`, `responses` (HTTP mocking).

**Spec:** `docs/2026-12-14-property-broker-design.md`

## Global Constraints

- Project root: `/Users/roy/Goals/Web/wb-property-broker/`; skill at `~/.claude/skills/wb-property-broker/SKILL.md`.
- Secrets only in `.env` (`GOOGLE_MAPS_API_KEY`, `EE_PROJECT`); `.env` git-ignored; never printed or logged.
- Property types: `flat`, `house`, `plot`, `commercial`. Listing kinds: `sale`, `rent`.
- Areas stored in sq ft. 1 katha = 720 sq ft. 1 decimal = 435.6 sq ft.
- Default budget ₹50,00,000 for every type; flats/houses default 1–3 BHK.
- Weights: flat Y40/T25/P35 · house Y35/T20/P35/L10 · plot T25/P60/L15 · commercial Y45/P25/C30.
- Grades: A ≥ 80 · B 65–79 · C 50–64 · D < 50. Rejected ⇒ grade D with label "Rejected" and reason.
- Price-rise score is always labelled "early estimate". Every report carries "Not financial advice."
- Plots always carry "Capital gain only, no rental income".
- Google Maps results cached in SQLite; satellite features refreshed at most every 90 days.
- Per-run browsing caps (in `config/settings.yaml`): 5 sale + 3 rent pages per locality per site.

## Review Focus

1. A listing missing price or area → rejected with reason "missing price/area", never a crash or a divide-by-zero. (Task 5)
2. Prices written "45 L", "₹45,00,000", "1.2 Cr" and plot sizes in katha/decimal → all parse to the same rupee and sq-ft units. (Task 2)
3. Fewer than 3 rent comparables, or none at all → yield marked low confidence; zero comps gives yield score 0 with note, not an exception. (Task 5)
4. Same flat on two sites → one record, both URLs kept. (Task 2)
5. Missing `GOOGLE_MAPS_API_KEY` or Earth Engine not authenticated → clear one-line message; satellite falls back to neutral 50 with a report note; transit enrichment skipped and listed as incomplete. (Tasks 3, 4)

---

## File Structure

```
wb-property-broker/
  pyproject.toml  .env.example  .gitignore  README.md
  config/  areas.yaml  transit.yaml  infra.yaml  market_value.yaml  costs.yaml  settings.yaml  waterlogging.yaml
  src/pb/
    cli.py          # typer app: ingest, enrich, satellite, score, report, watch, run
    config.py       # load + validate YAML configs
    db.py           # schema, connection, small query helpers
    models.py       # Listing, Scores dataclasses
    ingest.py       # parse/normalise JSON listings, dedupe, price history
    units.py        # price + area parsing
    maps.py         # Google geocode / routes / places with cache
    satellite.py    # Earth Engine built-up growth + flood features
    scoring/
      yield_.py  transport.py  price_rise.py  land.py  commercial.py  total.py
    costs.py        # total cost, EMI, cash flow
    watchlist.py
    report.py + templates/report.html.j2
  tests/ (mirrors src) + tests/fixtures/*.json
  skill/SKILL.md  skill/extraction-schema.json  skill/sites.md
  data/pb.sqlite (git-ignored)   reports/ (git-ignored)
```

---

### Task 1: Project scaffold, config and database

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `.env.example`, `src/pb/{__init__,config,db,models,cli}.py`, `config/areas.yaml`, `config/settings.yaml`
- Test: `tests/test_config.py`, `tests/test_db.py`

**Interfaces:**
- Produces:
  - `load_config(root: Path) -> Config` with `.areas: list[Area]` (`name, lat, lng, radius_km=1.5`), `.settings: dict`, and loaders for the other YAMLs (empty dict if file absent).
  - `connect(path: Path) -> sqlite3.Connection` (creates schema idempotently).
  - Tables: `listings`, `listing_urls(listing_id, source, url)`, `price_history(listing_id, seen_on, price)`, `geo_cache(key, json, fetched_on)`, `locality_features(locality, feature, value, as_of)`, `runs`, `scores(run_id, listing_id, component, value)`, `results(run_id, listing_id, total, grade, rejected_reason, notes_json)`, `watchlist(listing_id, added_on)`.
  - `@dataclass Listing`: `id, type, kind, locality, title, price, area_sqft, land_area_sqft, bhk, floor, maintenance, project, builder, rera_no, possession, furnishing, road_width_ft, land_type, approved_layout, corner, frontage, subtype, pre_leased_rent, lat, lng, first_seen, last_seen` (optionals default `None`).

- [ ] **Step 1:** `git init`; `uv init --package pb`; add deps; `.gitignore` covers `.env`, `data/`, `reports/`.
- [ ] **Step 2: Write failing tests** — `test_areas_loaded`: config has the 10 launch areas from spec §6, each with lat/lng inside Kolkata bbox (lat 22.3–22.9, lng 88.1–88.6). `test_schema_idempotent`: `connect()` twice on same file → no error, all tables listed above exist.
- [ ] **Step 3:** Run `uv run pytest tests/test_config.py tests/test_db.py -v` → FAIL.
- [ ] **Step 4:** Implement `config.py`, `db.py`, `models.py`, `areas.yaml`, `settings.yaml` (budget, BHK range, page caps, loan defaults: rate 8.75%, down payment 20%, tenure 20 years — my call), stub `cli.py` with `pb --help`.
- [ ] **Step 5:** Tests PASS; `uv run pb --help` lists commands.
- [ ] **Step 6:** Commit `scaffold, config, db schema`.

### Task 2: Ingest, unit parsing and dedupe

**Files:** Create `src/pb/units.py`, `src/pb/ingest.py`, `tests/fixtures/listings_sample.json`; Test `tests/test_units.py`, `tests/test_ingest.py`

**Interfaces:**
- Consumes: `connect`, `Listing`.
- Produces: `parse_price(s: str | int) -> int | None` (rupees), `parse_area(value: str | float, unit: str | None) -> float | None` (sq ft), `ingest_file(conn, path: Path, today: date) -> IngestStats(added, updated, merged, invalid)`. Input JSON format = `skill/extraction-schema.json` (written here too: one object per listing with `source, url, type, kind, locality, price, area, area_unit, …` matching `Listing` fields).

- [ ] **Step 1: Failing tests:**
  - `parse_price("45 L") == parse_price("₹45,00,000") == parse_price("45 Lac") == 4_500_000`; `parse_price("1.2 Cr") == 12_000_000`; `parse_price("price on request") is None`.
  - `parse_area(3, "katha") == 2160`; `parse_area(2, "decimal") == 871.2`; `parse_area("850 sq.ft", None) == 850`.
  - `test_dedupe_across_sites`: two fixture records, same project + BHK, areas 850/870, prices 42L/42.5L, different sources → 1 listing, 2 rows in `listing_urls`.
  - `test_price_change_recorded`: ingest same listing on two dates with new price → 2 `price_history` rows, `last_seen` updated.
  - `test_invalid_kept_flagged`: record without price → stored, counted in `invalid`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. Dedupe rule: same `type`, `locality`, normalised project (lower, alnum only) or both blank, same BHK, area within ±5%, price within ±3%.
- [ ] **Step 4:** Run → PASS. Add `pb ingest <file>` to CLI printing the stats.
- [ ] **Step 5:** Commit `ingest with unit parsing and dedupe`.

### Task 3: Google Maps enrichment with cache

**Files:** Create `src/pb/maps.py`, `config/transit.yaml` (structure + 3 sample stations; full data in Task 9); Test `tests/test_maps.py`

**Interfaces:**
- Consumes: `connect`, `load_config`.
- Produces:
  - `MapsClient(api_key: str, conn)` with `geocode(query: str) -> tuple[float,float] | None`, `walk_km(origin, dest) -> float | None`, `count_places(lat, lng, type: str, radius_m: int) -> int`. All cached in `geo_cache` keyed by request.
  - `enrich_listing(client, cfg, listing) -> dict` returning `{metro_km, metro_uc_km, rail_km, bus_stops_500m, commercial_poi_500m}`; nearest station chosen by straight-line distance first (top 3), then walking distance.
  - `enrich_all(conn, cfg) -> EnrichStats(done, skipped, failed)`; with no API key → returns all skipped and prints `GOOGLE_MAPS_API_KEY not set — transit scores skipped`.
- [ ] **Step 1: Failing tests** (HTTP mocked with `responses`): `test_geocode_cached` (second call makes no HTTP request); `test_enrich_picks_nearest_operational_metro` (status `operational` vs `under_construction` separated); `test_missing_key_skips_cleanly`.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement using Geocoding API, Routes API `computeRoutes` (WALK) and Places API (New) `searchNearby` with `bus_stop`, and `store|bank|restaurant` for commercial POI. Geocode query = `title + locality + ", Kolkata, West Bengal"`, fallback to area centre with flag `approx_location`.
- [ ] **Step 4:** Run → PASS. Add `pb enrich`.
- [ ] **Step 5:** Commit `google maps enrichment with cache`.

### Task 4: Satellite features (Earth Engine)

**Files:** Create `src/pb/satellite.py`; Test `tests/test_satellite.py`

**Interfaces:**
- Produces: `built_up_share(geom, year) -> float` (Dynamic World `built` mean probability > 0.5, median of year), `flood_share(geom) -> float` (JRC Global Surface Water occurrence ≥ 25% share of area), `refresh_localities(conn, cfg, today, force=False) -> list[str]` (skips localities with features newer than 90 days), `growth_percentiles(conn) -> dict[str, float]` (growth = share_latest − share_2018, percentile 0–100 across localities).
- [ ] **Step 1: Failing tests:** `test_percentiles` (pure: growth values {a:0.05,b:0.10,c:0.20} → c=100, a=0); `test_refresh_skips_fresh` (features dated 30 days ago → no EE call, using a fake EE adapter); `test_ee_unavailable_neutral` (adapter raises auth error → `refresh_localities` returns [] and `growth_percentiles` yields 50 for all, note recorded).
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement behind a thin `EEAdapter` (real one calls `ee.Initialize(project=EE_PROJECT)`), so tests inject a fake. Geometry = circle of `radius_km` around area centre.
- [ ] **Step 4:** Run → PASS. Add `pb satellite [--force]`.
- [ ] **Step 5:** Commit `earth engine built-up growth and flood features`.

### Task 5: Scoring

**Files:** Create `src/pb/scoring/*.py`; Test `tests/scoring/test_*.py`

**Interfaces:**
- Consumes: `Listing`, enrichment dict (Task 3), `growth_percentiles` (Task 4), configs.
- Produces:
  - `estimate_rent(conn, listing) -> RentEstimate(rent, comps, confidence: "ok"|"low"|"none")`
  - `yield_score(listing, rent, total_cost, cfg) -> tuple[float, float]` (score, net yield)
  - `transport_score(enr) -> float`, `price_rise_score(listing, locality_ctx) -> float`, `land_score(listing) -> float`, `commercial_location_score(listing, enr) -> float`
  - `score_listing(conn, cfg, listing, enr, ctx) -> Result(total, grade, components: dict, rejected_reason, why: list[str], risks: list[str])`
- Fixed values (spec §8; mappings marked * are my calls within the spec):
  - `lin(x, x0, x1)` = clamp 0–100 linear, x0→0, x1→100 (handles descending ranges).
  - Rent comps: same locality, type, kind=rent, same BHK (commercial: same subtype), area ±20%, seen ≤120 days; if <5, add neighbouring localities (nearest 2 by centre distance). confidence: ≥3 ok, 1–2 low, 0 none.
  - Net yield = (rent×11 − maintenance×12 − 5%* of annual rent property tax) ÷ total_cost. Residential `lin(net, 1.5, 5.5)`; commercial `lin(net, 3, 9)`; pre-leased uses actual rent.
  - Transport = 0.5·`lin(metro_km,3,0.5)` + 0.3·`lin(rail_km,4,0.7)` + 0.2·`lin(bus,0,4)`.
  - Price rise = 0.30·growth_pct + 0.25·infra (UC metro ≤1.5 km 100, ≤3 km 50, else 0; listed road project ≤2 km adds 25, cap 100) + 0.15·rent_trend (50 until 3 months of rent data; else `lin(annual_rent_change_pct, -5, 15)`*) + 0.15·`lin(price/market_value, 2.0, 1.0)`* + 0.15·`lin(psf_vs_median_pct, +20, -20)`*.
  - Land* = 0.60·`lin(road_width_ft, 8, 20)` + 0.25·(100 if land_type == "bastu" else 0) + 0.10·(100 if approved_layout) + 0.05·(100 if corner).
  - Commercial location* = 0.40·(100 if frontage) + 0.30·`lin(poi_500m, 0, 30)` + 0.30·`lin(metro_km, 3, 0.5)`.
  - Penalties: flood-prone locality (flood_share > 0.15 or in `waterlogging.yaml`) −8; builder flagged delayed in WBRERA cache −5; ground floor in flood-prone −3.
  - Rejects: missing price/area; flat/commercial under construction with no `rera_no`; psf > 30% below locality median with no reason; plot/house with `land_type` not `bastu` (incl. missing); plot `road_width_ft` < 8.
- [ ] **Step 1: Failing tests** (one file per component), including:
  - `test_flat_grade_A`: fixture flat with net yield 5.5%, metro 0.4 km, rail 0.6 km, 4 bus stops, price rise inputs all 100 → total 100, grade A.
  - `test_grade_boundaries`: totals 80→A, 79.9→B, 65→B, 64.9→C, 50→C, 49.9→D.
  - `test_plot_no_yield`: plot result has no `yield` component and `why`/`risks` include "Capital gain only, no rental income".
  - `test_missing_area_rejected` → grade D, reason "missing price/area".
  - `test_zero_comps`: rent confidence "none", yield score 0, risk "No rent comparables found".
  - `test_unregistered_uc_rejected`, `test_agricultural_plot_rejected`, `test_narrow_road_rejected`, `test_flood_penalty_applied` (−8).
  - `test_weights_sum_100` for each type.
- [ ] **Step 2:** Run `uv run pytest tests/scoring -v` → FAIL.
- [ ] **Step 3:** Implement. `why` = top 2 components ≥ 70 in words; `risks` = penalties, low confidence, approx location, rejects.
- [ ] **Step 4:** Run → PASS. Add `pb score` (writes `runs`, `scores`, `results`).
- [ ] **Step 5:** Commit `scoring engine`.

### Task 6: Costs, EMI and cash flow

**Files:** Create `src/pb/costs.py`, `config/costs.yaml` (placeholder rates, real values in Task 9); Test `tests/test_costs.py`

**Interfaces:**
- Produces: `total_cost(listing, cfg) -> CostBreakdown(price, stamp_duty, registration, gst, broker, total)`, `emi(principal: int, annual_rate: float, years: int) -> int`, `cash_flow(rent, emi, maintenance) -> int`. Task 5's `yield_score` consumes `total`.
- [ ] **Step 1: Failing tests:** `emi(4_000_000, 0.0875, 20) == 35_348` (±1); GST applies only when `possession` is under construction; stamp duty uses the slab in `costs.yaml` chosen by price; `cash_flow(20000, 30000, 2000) == -12000`.
- [ ] **Step 2:** FAIL → **Step 3:** implement → **Step 4:** PASS.
- [ ] **Step 5:** Commit `cost, emi and cash flow`.

### Task 7: Report

**Files:** Create `src/pb/report.py`, `src/pb/templates/report.html.j2`; Test `tests/test_report.py`

**Interfaces:**
- Consumes: `results`, `scores`, listings, `CostBreakdown`, run notes.
- Produces: `render_report(conn, run_id, out_dir: Path) -> tuple[Path, Path]` (`report.html`, `summary.md`).
- [ ] **Step 1: Failing tests** on a fixture run: HTML has "Top picks" with 5 rows ordered by score; one table per type present in data; each card shows grade, components, why, risks, total cost, EMI/cash flow, all URLs, Google Maps link; footer contains "Not financial advice", "early estimate", run date, and list of skipped sites; plot cards include Banglarbhumi link and the checklist (khatian, plot number, land classification, owner name); rejected listings appear in a collapsed "Rejected" section with reasons; `summary.md` has ≤10 rows.
- [ ] **Step 2:** FAIL → **Step 3:** implement (single self-contained HTML, inline CSS, no external assets) → **Step 4:** PASS.
- [ ] **Step 5:** Add `pb report` and `pb run [--offline]` (= enrich → satellite → score → report; `--offline` skips Maps and Earth Engine calls and uses cached or neutral values with report notes). Commit `html and markdown report`.

### Task 8: Watchlist

**Files:** Create `src/pb/watchlist.py`; Test `tests/test_watchlist.py`

**Interfaces:**
- Produces: `add(conn, listing_id)`, `remove(conn, listing_id)`, `changes(conn, since: date) -> list[Change(listing_id, kind: "price_drop"|"price_rise"|"delisted", old, new)]`. Delisted = not seen in the last 2 runs that covered its locality. Report shows a "Watchlist changes" section first when non-empty.
- [ ] **Step 1: Failing tests:** price 45L→42L → `price_drop`; listing absent from 2 runs → `delisted`; report includes the section.
- [ ] **Step 2–4:** FAIL → implement → PASS. CLI `pb watch add|remove|list`.
- [ ] **Step 5:** Commit `watchlist`.

### Task 9: Reference data (researched)

**Files:** Fill `config/transit.yaml`, `config/infra.yaml`, `config/market_value.yaml`, `config/costs.yaml`, `config/waterlogging.yaml`; Test `tests/test_config_data.py`

- [ ] **Step 1: Failing tests:** every transit station has `name, line, lat, lng, status ∈ {operational, under_construction}`; ≥ 1 operational station on each of Blue, Green, Purple, Orange lines; every area in `areas.yaml` has a `market_value` entry per type it lists; `costs.yaml` has stamp duty slabs, registration %, GST % for under-construction, broker %; every entry has a `source` URL and `as_of` date.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3:** Research with web search and the built-in browser (Kolkata Metro Rail Corporation / Metro Railway Kolkata, WB registration directorate, WBRERA, news on waterlogging), fill the files with sources. Where a market value can't be found per locality, use the best available figure and mark `confidence: low`.
- [ ] **Step 4:** PASS. Commit `reference data with sources`.

### Task 10: The skill

**Files:** Create `skill/SKILL.md`, `skill/sites.md`; finalise `skill/extraction-schema.json`; install by symlink `~/.claude/skills/wb-property-broker → /Users/roy/Goals/Web/wb-property-broker/skill`

- [ ] **Step 1:** Write `SKILL.md` per spec §11: trigger description; run steps (confirm budget/areas/types once → `pb satellite` → browse per `sites.md` within page caps → write JSON to `data/inbox/YYYY-MM-DD-<site>.json` matching the schema → `pb ingest` each → `pb run` → show `summary.md` in chat → offer to publish report as a private artifact); rules (stop at CAPTCHA/login walls and note the site; never type credentials; never score by hand; state sites read; "Not financial advice").
- [ ] **Step 2:** Write `sites.md`: per site, the search URL pattern per locality/type/budget, what fields to extract, and known quirks. Verify each pattern by opening it once in the built-in browser.
- [ ] **Step 3:** Use `anthropic-skills:skill-creator` to check the skill description triggers on "find me property deals in Kolkata", "property broker", "investment flats under 50 lakh"; and does not trigger on unrelated property questions.
- [ ] **Step 4:** Create the symlink; confirm the skill appears in a new session's skill list.
- [ ] **Step 5:** Commit `skill`.

### Task 11: End-to-end check

- [ ] **Step 1:** Offline: `uv run pytest -q` all pass; `pb ingest tests/fixtures/listings_sample.json && pb run --offline` produces a report with every section and neutral satellite/transit notes.
- [ ] **Step 2:** User does the one-time setup (spec §12) and fills `.env`.
- [ ] **Step 3:** Live run on 2 areas (New Town/Rajarhat, Behala/Joka), all 4 types: check the report by eye; spot-check 3 listings' metro distance on Google Maps and 1 yield by hand.
- [ ] **Step 4:** Record Maps API calls made (from `geo_cache` count) so the user knows the cost per run. Commit `e2e verified`.
