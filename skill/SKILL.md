---
name: wb-property-broker
description: Acts as a property broker for Kolkata and its suburbs — browses listing sites (99acres, MagicBricks, Housing.com, NoBroker, Square Yards) for flats, houses, plots and shops, then ranks and grades the deals on rental yield, metro/rail access and predicted price rise using Google Maps and Earth Engine data. Use when the user asks to find property deals or investment property in Kolkata or West Bengal, wants a "property broker", asks for flats/plots to buy and rent out (e.g. "investment flats under 50 lakh in Kolkata"), or asks to refresh, re-run or watch their property shortlist. Not for general property questions (stamp duty, legal checks, home loans) that need no listing search.
---

# West Bengal property broker

Toolkit: `/Users/roy/Goals/Web/wb-property-broker` (CLI `.venv/bin/pb`; run it from that folder).
The toolkit does all scoring. Your job is to read listing pages, write what they show as JSON, and run the toolkit.

## Run

1. **Confirm once** (one short message; if the user says "go", use the defaults):
   - Budgets — three bands, each reported separately: up to ₹50 L, ₹50–75 L, ₹75 L–1 Cr (`config/settings.yaml` → `budget_bands`).
   - Areas — the 10 in `config/areas.yaml`, or the ones the user names.
   - Types — flat, house, plot, commercial; flats/houses 1–3 BHK.
2. **Browse** with Claude in Chrome (`mcp__claude-in-chrome__*` tools; load them in one ToolSearch, call `tabs_context_mcp`, work in a new tab, close it at the end). If Chrome is not connected, fall back to the built-in browser and skip MagicBricks.
   Browse each site in `sites.md`, sale pages first, then rent pages (rents drive the yield).
   - At most 5 sale + 3 rent pages per area per site. Pause a few seconds between pages.
   - Write one JSON file per site: `data/inbox/YYYY-MM-DD-<site>.json`, an array matching `extraction-schema.json`.
     Copy values as shown ("45 L", "3 katha", "₹18,500"). Leave out what the page does not show. Never guess.
   - Then `.venv/bin/pb ingest data/inbox/YYYY-MM-DD-<site>.json` and read its counts.
3. **Score and report:** `.venv/bin/pb run --skipped-sites <comma list of sites you could not read>`.
   Add `--offline` only if `.env` has no keys yet (transit and satellite then use cache or neutral values).
4. **Show** `summary.md` in chat: the overall top 10, then the best in each budget band. Say which sites were read and which were skipped and why.
   Only listings scoring above `min_score` (50, in `config/settings.yaml`) are shown; the rest are counted as hidden.
5. **Open** `reports/<date>/report.html`. It is a KPI dashboard: four summary tiles (listings shown and hidden, best deal, best net yield, rejected), Top picks, the three budget bands side by side as ranked cards, tables by property type, then one card per listing (score bars, why/risks, a money grid with cash flow, land-record checklist for plots and houses, listing and Maps links). It is one offline HTML file, inline CSS, no scripts; the template is `src/pb/templates/report.html.j2` and the Superdesign project state is in `.superdesign/`.
6. **Offer** to publish `report.html` as a private artifact. Offer `pb watch add <id>` for listings the user likes.

## Rules

- A CAPTCHA, block page or login wall ends that site for this run: note it, skip it, never work around it.
- Never type credentials or personal details, never submit forms (Banglarbhumi included). Search boxes and filters are fine.
- Never score, rank or grade by hand; quote the toolkit's numbers.
- Do not print or echo `.env`. The user creates the Google Cloud / Earth Engine accounts and pastes keys themselves.
- Every answer that recommends a listing ends with: price-rise scores are an early estimate; this is not financial advice and I am not a licensed advisor.

## Other commands

`pb enrich` (Maps only) · `pb satellite [--force]` · `pb score [--area NAME]` · `pb report [--run N]` · `pb watch add|remove|list`.

## First-time setup (the user does this)

1. Google Cloud project with Geocoding, Places and Routes APIs on; an API key restricted to them.
2. Register the project for Earth Engine (non-commercial); run `earthengine authenticate`.
3. Copy `.env.example` to `.env` and fill `GOOGLE_MAPS_API_KEY` and `EE_PROJECT`.
