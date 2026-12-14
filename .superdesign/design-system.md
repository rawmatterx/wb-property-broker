# Design system — WB Property Broker report

## Product context
A static HTML report produced by a local Python tool (one file per run, opened offline, sometimes printed). It ranks Kolkata and suburb property listings (flats, houses, plots, commercial) for an individual investor who wants to buy and rent out. Job to be done: in under a minute, see the best deals per budget band (Up to ₹50 L, ₹50–75 L, ₹75 L–1 Cr), why each scored what it did, and the money (cost, EMI, rent, yield, cash flow), then click through to the listing and Google Maps.

Content (all real, keep all of it): title + run meta line; run notes; watchlist changes; Top picks table; Best-in-band tables; per-type tables; "Every graded listing" cards (grade badge, score/100, meta line, score bars per factor with weights, Why / Risks lists, Money facts, land-record checklist box for plots and houses, listing + Maps links); collapsible Rejected list; footer method note and "Not financial advice" disclaimer. Grades: A ≥ 80, B 65–79, C 50–64 (only scores above 50 are shown).

## Constraints (hard)
- Single self-contained HTML file: inline <style> only, no external fonts, no CDN, no JavaScript required, no images. Must work offline and print cleanly (A4, light background).
- Rupee amounts in Indian style (₹22.0 L, ₹1.2 Cr). Numbers right-aligned with tabular figures.
- Must keep "Not financial advice" visible in the footer. No invented data.
- Must render with Jinja loops: repeated rows/cards share one markup pattern.

## Visual direction — modern dashboard, light
- Font: system UI stack only (-apple-system, "Segoe UI", Roboto, sans-serif). Base 15px/1.5.
- Palette (keep): ink #1d2430, muted #5e6878, line #dde2ea, page bg #f6f7f9, surface #ffffff. Grades: A #1f7a4d, B #2f6db5, C #b07a12, D #b23b3b (use as solid badges and as 10% tints). Accent = B blue #2f6db5. Warning tint #fff8e8 / #f0dfb4. Info tint #eef3fb / #cddcf3.
- Radius 10–12px surfaces, 6px badges/pills. Very soft shadow at most (0 1px 2px rgba(29,36,48,.06)). 8px spacing grid.
- Summary KPI tiles at top; tables with sticky-feel header, zebra or hover-free (static), score shown as number + small bar; cards in a clear 3-column layout (Scores / Why & Risks / Money) collapsing to 1 column under 760px.
- No gradients, no neon, no decorative serif, no emoji icons.
