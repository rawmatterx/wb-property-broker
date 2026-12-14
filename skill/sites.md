# Listing sites (checked 2026-12-14 in the built-in browser)

Use the built-in browser unless noted. `<loc>` is the area's slug (e.g. `new-town`, `rajarhat`, `behala`, `dum-dum`).
Always copy: url, title, price, area (+unit), bhk, floor, possession, project, builder, rera_no, locality.
Plots/houses also: road_width_ft, land_type (only if stated), corner, approved_layout. Shops: frontage, pre_leased_rent.

## 99acres — works
- Sale: `https://www.99acres.com/property-in-<loc>-kolkata-<zone>-ffid` (zone: east | north | south | west, as 99acres uses it — e.g. `new-town-kolkata-east`, `joka-kolkata-south`). Pages: append `-page-2`, `-page-3`.
- Rent: `https://www.99acres.com/property-for-rent-in-<loc>-kolkata-<zone>-ffid`.
- If a locality URL 404s, open `https://www.99acres.com/property-in-kolkata-ffid` and tick the locality under "Localities".
- Budget and type filters are applied in the page (the URL does not change): set Budget max to the band's top.
- Quirks: plot prices also show "₹/kottah" — use the total price. Project cards (`npxid`) are price ranges, not one listing; skip them.

## Housing.com — works
- Sale: `https://housing.com/in/buy/kolkata/<loc>-gid/`; plots `.../<loc>-gid/plots-fid/`, houses `.../house-fid/`. Pages: `?page=2`.
- Rent: `https://housing.com/in/rent/kolkata/<loc>-gid/`.
- Quirk: always keep `kolkata/` in the path — `/in/buy/kolkata/new_town` was sent to New Town, **Asansol**. Check the page heading says Kolkata.
- Many cards are projects with a size/price range; take a single-unit listing only when the card shows one price and one size.

## Square Yards — works
- Sale: `https://www.squareyards.com/sale/property-for-sale-in-<loc>-kolkata`. Pages: `?page=2`.
- Prices show as "₹ 70 L" / "₹ 1.86 Cr". Many results are above ₹1.2 Cr; keep only those within the top band.

## NoBroker — search box needed
- Direct URLs do not resolve the locality (`/property/rent/kolkata/New%20Town` shows no results).
- Open `https://www.nobroker.in/`, choose Rent (or Buy), set city to Kolkata, type the locality, pick the suggestion, Search.
- Best source of owner rents. Shows "Log in" prompts for contact details — ignore them; never log in.

## MagicBricks — Claude in Chrome only
- The built-in browser is not allowed to open magicbricks.com. Use it only via Claude in Chrome, with the user's OK; otherwise add `magicbricks` to `--skipped-sites`.
- Search from the home page: Buy, Kolkata, locality, budget; pages via the "Next" link.
