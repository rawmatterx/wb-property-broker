# WB Property Broker — Design

Date: 2026-12-14 · Status: draft for approval

## 1. Intent

A Claude skill that acts as a personal property broker for **Kolkata and its suburbs**. On request it
searches listing sites for **flats, independent houses, plots and small commercial units (shops,
offices)** to **buy and rent out** (plots: buy and hold), scores each property, and hands back a
**ranked list plus a report that grades every deal** (A / B / C / D) with reasons and risks.

The user's goal is a rental investment that also gains in value: find flats that are fairly priced
or under-priced, rent well, and sit in areas likely to grow.

## 2. Goals, non-goals, anti-goals

**Goals**
- Ranked shortlist + graded report on every run.
- Score on the user's three factors: **rental yield**, **public-transport access**, **future price rise**.
- Use Google Maps data (distances, nearby places) and Google Earth Engine satellite data (built-up growth).
- Same flat + same data ⇒ same score (scoring lives in code, not in Claude's judgment).
- Keep history between runs so the price-rise model can improve over time.

**Non-goals (v1)**
- Areas outside Kolkata + suburbs (Siliguri, Durgapur, etc.).
- Agricultural land and large commercial buildings (whole buildings, warehouses, malls).
- A hosted web app or a background crawler that runs by itself.
- Contacting sellers or brokers on the user's behalf.

**Anti-goals (a failure even if it "works")**
- Presenting the price-rise number as a sure prediction. It is labelled *early estimate*.
- Hammering listing sites, bypassing logins or CAPTCHAs, or anything that gets the user blocked.
- Recommending a flat with obvious red flags (no RERA, title-risk pricing) because its score is high.
- Leaking API keys (never printed, never shared).

## 3. Constraints

- **Listing sites** (99acres, MagicBricks, Housing.com, NoBroker, Square Yards) forbid bulk scraping.
  Listings are read by Claude in the built-in browser (or Claude in Chrome when a site needs the
  user's sign-in) at a modest pace: a capped number of pages per site per run, with pauses.
  If a CAPTCHA or block appears, that site is skipped for the run and noted in the report.
- **Google Maps Platform** (Geocoding, Places, Routes/Distance Matrix) is paid beyond the monthly
  free credit. Results are cached in the database so a locality or a listing is looked up once.
- **Google Earth Engine** is free for non-commercial use and needs the user's own sign-up and a
  Google Cloud project. Satellite features are per locality and refreshed at most every 90 days.
- **No free historical price dataset** exists for Kolkata, so v1's price-rise score is built from
  leading indicators; a learned model comes only after enough saved history (target: ≥ 6 months).
- Claude cannot create the user's accounts or type their API keys. The user does those setup steps.
- Not financial advice: every report carries that line.

## 4. Approaches considered

| # | Approach | Trade-off | Outcome |
|---|---|---|---|
| 1 | Instructions-only skill: Claude browses and calculates by hand | No setup, but no history, inconsistent scores, satellite part is guesswork | Rejected |
| 2 | **Skill + local Python toolkit + SQLite** | Some setup (2 API sign-ups); consistent scores, real satellite signal, history | **Chosen by user** |
| 3 | Hosted app with scheduled crawler + dashboard | Most automatic; much more to build, costs, ToS breach and blocking | Rejected |

User's direction: option 2; Claude does most of the work; use built-in browser or Chrome as needed.

## 5. How it fits together

```
User: "find me deals"  ──►  Skill (SKILL.md) drives the run
                              │
   1. Confirm budget / areas / BHK (defaults: ≤ ₹50L, all areas, 1–3 BHK)
   2. Browse listing sites (sale + rent) ──► Claude extracts JSON ──► pb ingest
   3. pb enrich     → geocode, transit distances, nearby places (Google Maps, cached)
   4. pb satellite  → per-locality built-up growth (Earth Engine, refresh ≤ 90 days)
   5. pb score      → component scores, grade, red flags, total cost, EMI / cash flow
   6. pb report     → report.html + summary.md
   7. Claude presents top results in chat; offers to publish the report as a private artifact
```

**Locations**
- Toolkit, data and docs: `/Users/roy/Goals/Web/wb-property-broker/`
- Skill: `~/.claude/skills/wb-property-broker/SKILL.md` (personal skill, usable from any session),
  pointing at the toolkit folder.
- Secrets: `wb-property-broker/.env` (`GOOGLE_MAPS_API_KEY`, `EE_PROJECT`), git-ignored, never echoed.

**Tech:** Python 3.12 managed with `uv`; `requests`, `earthengine-api`, `pandas`, `jinja2`, `sqlite3`,
`pytest`. CLI entry point `pb`.

## 6. Coverage (launch areas)

Each is a named locality with a centre point and a 1.5 km radius (editable in `config/areas.yaml`):

New Town / Rajarhat · Kaikhali / VIP Road · Dum Dum · Madhyamgram / Barasat · Behala / Joka ·
Garia / Narendrapur / Sonarpur · Baranagar / Dakshineswar · Howrah / Shibpur ·
Uttarpara / Konnagar · Rajpur.

Transit reference list (`config/transit.yaml`): operational metro stations (Blue, Green, Purple,
Orange, Yellow lines), suburban railway stations, and **under-construction** metro stations with a
status field, kept as a hand-maintained file because no reliable API lists them.

## 7. Data captured per listing

**Property types:** `flat`, `house` (independent house / villa / duplex), `plot` (residential land),
`commercial` (shop, office space, showroom).

Common: source, URL, type, sale/rent, locality, price or monthly rent, area, first-seen and
last-seen dates. Areas are stored in sq ft; plot sizes given in **katha** (1 katha = 720 sq ft)
or decimal are converted.

By type:
- **Flat:** project, builder, RERA number, BHK, carpet/super area, maintenance, floor,
  age / possession status, furnishing.
- **House:** land area + built-up area, floors, BHK, age, road width in front (if stated).
- **Plot:** land area, road width, corner/facing, land type as stated (e.g. *bastu* homestead vs
  agricultural), boundary wall, whether in an approved layout.
- **Commercial:** sub-type (shop/office), carpet area, floor, main-road frontage, existing tenant and
  rent (if pre-leased), maintenance. Rent listings are captured too; they are the comparables for the
yield estimate. Duplicates across sites are merged by project + BHK + area ± 5% + price ± 3%.

## 8. Scoring (fixed formula, in code)

All component scores are 0–100.

**8.1 Rental yield (weight 40%)**
- Estimated rent = median rent-per-sq-ft of comparables (same locality, same BHK, area ± 20%,
  seen in last 120 days; widen to neighbouring locality if < 5 comps) × flat's area.
- Gross yield = rent × 12 ÷ price. Net yield = (rent × 11 − maintenance × 12 − property tax est.) ÷ total cost.
- Score = linear on **net** yield: 1.5% → 0, 5.5% → 100, clamped.
- Confidence shown (comp count); < 3 comps ⇒ yield marked "low confidence".

**8.2 Transport access (weight 25%)**
- Walking distance (Google Routes) to nearest **operational** metro station: ≤ 0.5 km → 100, ≥ 3 km → 0, linear.
- To nearest suburban railway station: ≤ 0.7 km → 100, ≥ 4 km → 0.
- Bus stops within 500 m (Places): 0 → 0, ≥ 4 → 100.
- Transport = 0.5·metro + 0.3·rail + 0.2·bus.

**8.3 Future price rise — early estimate (weight 35%)**
| Signal | Share | Source |
|---|---|---|
| Built-up growth of the locality, 2018 → latest (percentile across launch areas) | 30% | Earth Engine: Dynamic World "built" class / Sentinel‑2 NDBI |
| Upcoming infrastructure: under-construction metro station ≤ 1.5 km (100) / ≤ 3 km (50); listed flyover/road project | 25% | `transit.yaml`, `infra.yaml` |
| Rent trend of locality (from saved rent listings; neutral 50 until 3 months of data) | 15% | own database |
| Price ÷ government market value (lower ⇒ more headroom) | 15% | WB registration market value, stored per locality in `config/market_value.yaml` |
| Price per sq ft vs locality median (discount ⇒ higher) | 15% | own database |

Once ≥ 6 months of price history exists, a regression on these signals can replace the fixed shares
(future work, not v1).

**8.4 Extra components for other property types**
- **Land quality (plots, houses):** road width (≥ 20 ft → 100, ≤ 8 ft → 0), land type homestead
  (*bastu*) = full marks / other = 0 pending conversion, approved layout, corner plot bonus.
- **Commercial location (shops, offices):** main-road frontage, density of shops/offices/banks within
  500 m (Places), distance to the nearest metro or railway station (footfall proxy).
- **Commercial yield** uses commercial rent comparables only; scale 3% → 0, 9% → 100 (net), because
  commercial rents run higher than residential. A pre-leased unit uses its actual rent.

**8.5 Weights by property type**

| Type | Yield | Transport | Price rise | Land quality | Commercial location |
|---|---|---|---|---|---|
| Flat | 40 | 25 | 35 | — | — |
| House | 35 | 20 | 35 | 10 | — |
| Plot | — (no rent) | 25 | 60 | 15 | — |
| Commercial | 45 | — | 25 | — | 30 |

Plots earn no rent, so they're marked **"capital gain only, no rental income"** on every card.

**8.6 Total and grade**
- Total = weighted sum per the table above − penalties.
- Penalties: flood/waterlogging-prone locality −8 (JRC Global Surface Water + known-waterlogging list);
  builder with a delayed or lapsed WBRERA project −5; ground floor in a flood-prone area −3.
- Grade: **A ≥ 80 · B 65–79 · C 50–64 · D < 50**.
- **Automatic reject (grade D, "Rejected", with reason), whatever the score:**
  under-construction project with no WBRERA registration; price per sq ft > 30% below locality median
  with no stated reason (possible title/legal issue); listing missing area or price;
  plot or house whose stated land type is agricultural or unclear (conversion and mutation risk);
  plot reached only by a road under 8 ft.
- **Land-record check (plots, houses):** the report links the West Bengal land-record portal
  (Banglarbhumi) and lists what to verify there: the khatian (record of rights), plot number, land
  classification and owner name. Claude does not log in or submit forms on that site for the user.

## 9. Add-ons

- **Total cost**: price + stamp duty + registration fee + GST (under-construction) + estimated
  broker fee; rates in `config/costs.yaml`.
- **EMI and cash flow**: EMI at a configurable loan rate / down payment / tenure; monthly rent − EMI − maintenance.
- **Watchlist**: listings the user stars; later runs flag price drops or delisting.
- **Builder check**: WBRERA project status for the named builder, cached.

## 10. Output

- `reports/YYYY-MM-DD/report.html`: **"Top picks" across all types** (best 5 by score), then **one
  ranked table per property type** (flats, houses, plots, commercial) because yields and weights differ
  by type. Each table: rank, property, price, grade, score, yield, metro distance. Then one card per property: grade, three component scores, "Why" and "Risks" lines, total cost, EMI / cash flow,
  link to listing, map link. Per-area section with satellite growth figure and transit notes.
  Footer: data sources, run date, sites skipped, "early estimate" and not-financial-advice notes.
- `reports/YYYY-MM-DD/summary.md`: top 10 in plain text for chat.
- Claude shows the top results in chat and offers to publish the report as a private artifact.

## 11. Skill behaviour (SKILL.md)

Triggers on requests like "find me property deals", "property broker", "Kolkata flat investment".
Steps as in §5. Rules: confirm budget/areas once per run (defaults if user says "go"); cap pages per
site per run (default 5 sale + 3 rent pages per locality); stop on CAPTCHA/login walls rather than
work around them; never enter credentials; state which sites were read; always run `pb score` rather
than scoring by hand.

## 12. Setup the user does once

1. Create a Google Cloud project, enable Geocoding, Places and Routes APIs, create an API key restricted to those APIs.
2. Register that project for Earth Engine (non-commercial), then run `earthengine authenticate`.
3. Put the key and project ID in `.env`.

## 13. Left to the builder

Exact page selectors / extraction prompts per site; Earth Engine collection choice details
(Dynamic World vs NDBI thresholds); dedupe tuning; HTML styling; initial values in
`market_value.yaml`, `transit.yaml`, `infra.yaml`, `costs.yaml` (researched and sourced during build).

## 14. Calls Claude made (user to check)

Weights 40/25/35 for flats and the per-type weight table; grade thresholds; auto-reject rules and
penalties; launch areas; default budget ₹50L for every type and 1–3 BHK for flats/houses; separate ranked
table per type plus a cross-type "Top picks"; commercial yield scale 3–9%; plots scored with no yield; net yield rather than gross for scoring; SQLite + Python + `uv`; skill as a personal skill
pointing to the toolkit folder; satellite refresh every 90 days; page caps per site.
