# Listing sites (checked 2026-12-14)

Use Claude in Chrome (the user's Chrome; it may already be signed in to some sites — never use those sign-ins to contact owners or post anything). `<loc>` is the area's slug (e.g. `new-town`, `rajarhat`, `behala`, `dum-dum`).
Always copy: url, title, price, area (+unit), bhk, floor, possession, project, builder, rera_no, locality.
Plots/houses also: road_width_ft, land_type (only if stated), corner, approved_layout. Shops: frontage, pre_leased_rent.

## 99acres — works
- Sale: `https://www.99acres.com/property-in-<loc>-kolkata-<zone>-ffid` (zone: east | north | south | west, as 99acres uses it — e.g. `new-town-kolkata-east`, `joka-kolkata-south`). Pages: append `-page-2`, `-page-3`.
- Rent: `https://www.99acres.com/property-for-rent-in-<loc>-kolkata-<zone>-ffid`.
- If a locality URL 404s, open `https://www.99acres.com/property-in-kolkata-ffid` and tick the locality under "Localities".
- 2026-12-14: rent pages for Belgharia returned a "Security checkup" CAPTCHA. Stop there; do not tick it. Try again another day.
- Budget and type filters are applied in the page (the URL does not change): set Budget max to the band's top.
- Quirks: plot prices also show "₹/kottah" — use the total price. Project cards (`npxid`) are price ranges, not one listing; skip them.

## Housing.com — works
- Sale: `https://housing.com/in/buy/kolkata/<loc>-gid/`; plots `.../<loc>-gid/plots-fid/`, houses `.../house-fid/`. Pages: `?page=2`.
- Rent: `https://housing.com/in/rent/kolkata/<loc>-gid/`.
- Quirk: always keep `kolkata/` in the path — `/in/buy/kolkata/new_town` was sent to New Town, **Asansol**. Check the page heading says Kolkata.
- Many cards are projects with a size/price range; take a single-unit listing only when the card shows one price and one size.

## Square Yards — works
- Sale: `https://www.squareyards.com/sale/property-for-sale-in-<loc>-kolkata`. Pages: `?page=2`.
- Prices show as "₹ 70 L" / "₹ 1.86 Cr". Many results are above ₹1 Cr; keep only those within the top band.
- Rent: `https://www.squareyards.com/rent/property-for-rent-in-<loc>-kolkata` (also `/rent/apartments-for-rent-in-<loc>-kolkata`, mostly the same cards). `flats-for-rent`, `N-bhk-…` and `independent-house-for-rent` slugs 404/410. Rents show as "₹ 12,000" (monthly).
- Card data sits in attributes on `.listing-card [data-propertylink]`: data-propertytype, data-totalprice, data-area, data-unittype, data-sublocalityname, data-projectname, data-propstatus. Fetching the page from the page's own JavaScript works; `?page=N` fetched that way returns page 1.
- 404 slugs seen: belgharia rent, khardah sale. Rent search pages often show listings from nearby areas (Chinar Park, Salt Lake): map each card's sublocality, not the searched slug.
- Ring suburbs (Sodepur, Belgharia, Barrackpore) have almost no rent listings here (2026-12-14: 0, 0, 1 flats).

## NoBroker — search box needed
- Direct URLs do not resolve the locality (`/property/rent/kolkata/New%20Town` shows no results).
- Open `https://www.nobroker.in/`, choose Rent (or Buy), set city to Kolkata, type the locality, pick the suggestion, Search.
- Best source of owner rents. Shows "Log in" prompts for contact details — ignore them; never log in.
- 2026-12-14: SEO URLs (`/flats-for-rent-in-<loc>_kolkata`) redirect to the home page, and the site's own rent search found "0 Rental Homes" within 2 km of Sodepur. Little Kolkata coverage.

## MagicBricks — Claude in Chrome only
- The built-in browser cannot open magicbricks.com; Claude in Chrome can (the user asked to use Chrome, 2026-12-14). If Chrome is not connected, add `magicbricks` to `--skipped-sites`.
- Search from the home page: Buy, Kolkata, locality, budget; pages via the "Next" link.
