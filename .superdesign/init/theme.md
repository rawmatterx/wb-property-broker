# Theme

## Part 1 — token summary
- Colors: --ink #1d2430, --muted #5e6878, --line #dde2ea, --bg #f6f7f9, --card #fff; grades --A #1f7a4d, --B #2f6db5, --C #b07a12, --D #b23b3b; table head bg #fafbfc; bar track #e8ecf2; land box bg #fff8e8 border #f0dfb4; notes bg #eef3fb border #cddcf3
- Font: system stack (-apple-system, Segoe UI, Roboto, sans-serif) 15px/1.5; h1 26px, h2 19px, h3 17px, th/h4 12–13px uppercase .04em letter-spacing
- Radius: tables 8px, cards 10px, badges 4px. No shadows. Breakpoint 760px (tables scroll horizontally).

## Part 2 — raw source (src/pb/templates/report.html.j2)
```html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Property deals — {{ run_date }}</title>
<style>
  :root { --ink:#1d2430; --muted:#5e6878; --line:#dde2ea; --bg:#f6f7f9; --card:#fff;
          --A:#1f7a4d; --B:#2f6db5; --C:#b07a12; --D:#b23b3b; }
  * { box-sizing:border-box; }
  body { margin:0; font:15px/1.5 -apple-system,"Segoe UI",Roboto,sans-serif; color:var(--ink); background:var(--bg); }
  main { max-width:1080px; margin:0 auto; padding:28px 20px 60px; }
  h1 { font-size:26px; margin:0 0 4px; } h2 { font-size:19px; margin:34px 0 10px; }
  .sub { color:var(--muted); margin:0 0 18px; }
  table { width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:8px; overflow:hidden; }
  th, td { text-align:left; padding:8px 10px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { font-size:12px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); background:#fafbfc; }
  td.num, th.num { text-align:right; font-variant-numeric:tabular-nums; }
  .g { display:inline-block; min-width:26px; text-align:center; font-weight:700; color:#fff; border-radius:4px; padding:0 6px; }
  .gA{background:var(--A)} .gB{background:var(--B)} .gC{background:var(--C)} .gD{background:var(--D)}
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; margin:14px 0; }
  .card h3 { margin:0 0 2px; font-size:17px; } .meta { color:var(--muted); font-size:13px; }
  .cols { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:14px; margin-top:12px; }
  .cols h4 { margin:0 0 4px; font-size:13px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); }
  .cols ul { margin:0; padding-left:18px; } .bar { height:6px; background:#e8ecf2; border-radius:3px; margin:2px 0 6px; }
  .bar span { display:block; height:6px; border-radius:3px; background:var(--B); }
  dl { display:grid; grid-template-columns:auto 1fr; gap:2px 12px; margin:0; } dt { color:var(--muted); } dd { margin:0; }
  .neg { color:var(--D); } a { color:var(--B); word-break:break-all; }
  .land { margin-top:12px; padding:10px 12px; background:#fff8e8; border:1px solid #f0dfb4; border-radius:8px; }
  details { margin-top:30px; } summary { cursor:pointer; font-weight:600; font-size:17px; }
  .notes { background:#eef3fb; border:1px solid #cddcf3; border-radius:8px; padding:10px 14px; margin:0 0 14px; }
  @media (max-width: 760px) { table { display:block; overflow-x:auto; white-space:nowrap; } }
  footer { margin-top:40px; padding-top:14px; border-top:1px solid var(--line); color:var(--muted); font-size:13px; }
</style>
</head>
<body><main>
<h1>Property deals — Kolkata &amp; suburbs</h1>
<p class="sub">Run {{ run_id }} · {{ run_date }} · Budgets: {{ band_labels|join(' · ') }} · {{ cards|length }} above {{ cutoff|round|int }}{% if below_cutoff %} ({{ below_cutoff }} hidden below the cutoff){% endif %}, {{ rejected|length }} rejected · areas: {{ localities|join(", ") }}</p>
{% if notes %}<div class="notes"><strong>Notes for this run:</strong><ul>{% for n in notes %}<li>{{ n }}</li>{% endfor %}</ul></div>{% endif %}

{% if watch_changes %}
<h2 id="watchlist-changes">Watchlist changes</h2>
<table><tr><th>Listing</th><th>Change</th><th class="num">Was</th><th class="num">Now</th></tr>
{% for c in watch_changes %}<tr><td>{{ c.title }}</td><td>{{ c.kind|replace("_"," ") }}</td><td class="num">{{ c.old|inr }}</td><td class="num">{{ c.new|inr }}</td></tr>{% endfor %}
</table>
{% endif %}

<h2>Top picks</h2>
<table id="top-picks"><tr><th>Grade</th><th class="num">Score</th><th>Type</th><th>Listing</th><th>Area</th><th class="num">Price</th><th class="num">Net yield</th></tr>
{% for i in top %}<tr data-score="{{ '%.1f'|format(i.total) }}"><td><span class="g g{{ i.grade }}">{{ i.grade }}</span></td><td class="num">{{ '%.0f'|format(i.total) }}</td><td>{{ i.type }}</td><td><a href="#l{{ i.id }}">{{ i.title }}</a></td><td>{{ i.locality }}</td><td class="num">{{ i.price|inr }}</td><td class="num">{{ i.x.net_yield|pct }}</td></tr>{% endfor %}
</table>

{% for b, rows in band_tops %}
<h2>Best in {{ b.label }}</h2>
<table id="band-{{ b.key }}"><tr><th>Grade</th><th class="num">Score</th><th>Type</th><th>Listing</th><th>Area</th><th class="num">Price</th><th class="num">Net yield</th></tr>
{% for i in rows %}<tr><td><span class="g g{{ i.grade }}">{{ i.grade }}</span></td><td class="num">{{ '%.0f'|format(i.total) }}</td><td>{{ i.type }}</td><td><a href="#l{{ i.id }}">{{ i.title }}</a></td><td>{{ i.locality }}</td><td class="num">{{ i.price|inr }}</td><td class="num">{{ i.x.net_yield|pct }}</td></tr>{% endfor %}
</table>
{% endfor %}

{% for t, rows in by_type.items() if rows %}
<h2>{{ type_titles[t] }}</h2>
<table id="table-{{ t }}"><tr><th>Grade</th><th class="num">Score</th><th>Listing</th><th>Area</th><th class="num">Price</th><th class="num">₹/sq ft</th><th class="num">{% if t == 'plot' %}Road (ft){% else %}Net yield{% endif %}</th></tr>
{% for i in rows %}<tr><td><span class="g g{{ i.grade }}">{{ i.grade }}</span></td><td class="num">{{ '%.0f'|format(i.total) }}</td><td><a href="#l{{ i.id }}">{{ i.title }}</a></td><td>{{ i.locality }}</td><td class="num">{{ i.price|inr }}</td><td class="num">{{ '{:,}'.format(i.x.psf) if i.x.psf else '–' }}</td><td class="num">{% if t == 'plot' %}{{ '%g'|format(i.road) if i.road else '–' }}{% else %}{{ i.x.net_yield|pct }}{% endif %}</td></tr>{% endfor %}
</table>
{% endfor %}

<h2>Every graded listing</h2>
{% for i in cards %}
<div class="card" data-type="{{ i.type }}" id="l{{ i.id }}">
  <h3><span class="g g{{ i.grade }}">{{ i.grade }}</span> {{ i.title }} <span class="meta">· score {{ '%.0f'|format(i.total) }}/100 · grade {{ i.grade }}</span></h3>
  <div class="meta">{{ i.type }} · {{ i.locality }}{% if i.bhk %} · {{ i.bhk }} BHK{% endif %} · {{ '{:,.0f}'.format(i.area) }} sq ft · {{ i.price|inr }}{% if i.possession %} · {{ i.possession|replace("_"," ") }}{% endif %}{% if i.rera %} · WBRERA {{ i.rera }}{% endif %}</div>
  <div class="cols">
    <div><h4>Scores</h4>
      {% for label, w, v in i.components %}<div>{{ label }} <span class="meta">(weight {{ w }})</span> — {{ '%.0f'|format(v) if v is not none else '–' }}</div><div class="bar"><span style="width:{{ v or 0 }}%"></span></div>{% endfor %}
    </div>
    <div><h4>Why</h4>{% if i.why %}<ul>{% for w in i.why %}<li>{{ w }}</li>{% endfor %}</ul>{% else %}<p class="meta">No standout strengths.</p>{% endif %}
      <h4 style="margin-top:10px">Risks</h4>{% if i.risks %}<ul>{% for r in i.risks %}<li>{{ r }}</li>{% endfor %}</ul>{% else %}<p class="meta">None flagged.</p>{% endif %}
    </div>
    <div><h4>Money</h4><dl>
      {% if i.x.cost %}<dt>Total cost</dt><dd>{{ i.x.cost.total|inr }} <span class="meta">(stamp {{ i.x.cost.stamp_duty|inr }}, reg. {{ i.x.cost.registration|inr }}{% if i.x.cost.gst %}, GST {{ i.x.cost.gst|inr }}{% endif %}, broker {{ i.x.cost.broker|inr }})</span></dd>{% endif %}
      <dt>EMI</dt><dd>{{ i.x.emi|inr }}/month on {{ i.x.loan_principal|inr }} loan</dd>
      {% if i.x.rent %}<dt>Est. rent</dt><dd>{{ i.x.rent|inr }}/month <span class="meta">({{ i.x.rent_confidence }}, {{ i.x.rent_comps }} comps)</span></dd>
      <dt>Yield</dt><dd>gross {{ i.x.gross_yield|pct }}, net {{ i.x.net_yield|pct }}</dd>
      <dt>Cash flow</dt><dd class="{{ 'neg' if i.x.cash_flow is not none and i.x.cash_flow < 0 }}">{{ i.x.cash_flow|inr }}/month</dd>{% endif %}
      {% if i.x.psf_vs_median_pct is not none %}<dt>vs area</dt><dd>{{ '%+.0f'|format(i.x.psf_vs_median_pct) }}% vs median ₹/sq ft</dd>{% endif %}
      {% if i.enr.get('metro_km') is not none %}<dt>Metro</dt><dd>{{ i.enr.metro_km }} km walk ({{ i.enr.metro_station }})</dd>{% endif %}
      {% if i.enr.get('rail_km') is not none %}<dt>Rail</dt><dd>{{ i.enr.rail_km }} km walk ({{ i.enr.rail_station }})</dd>{% endif %}
    </dl></div>
  </div>
  {% if i.type in ('plot', 'house') %}
  <div class="land"><strong>Check the land record before paying any token money</strong> on <a href="{{ banglarbhumi }}">{{ banglarbhumi }}</a> (Know Your Property, free, no login):
    <ul>{% for c in checklist %}<li>{{ c }}</li>{% endfor %}</ul></div>
  {% endif %}
  <p class="meta">Listing: {% for u in i.urls %}<a href="{{ u }}">{{ u }}</a>{% if not loop.last %} · {% endif %}{% endfor %} · <a href="{{ i.maps }}">Open in Google Maps (google.com/maps)</a></p>
</div>
{% endfor %}

<details id="rejected"><summary>Rejected ({{ rejected|length }})</summary>
<table><tr><th>Listing</th><th>Area</th><th class="num">Price</th><th>Reason</th><th>Link</th></tr>
{% for i in rejected %}<tr><td>{{ i.title }}</td><td>{{ i.locality }}</td><td class="num">{{ i.price|inr }}</td><td>{{ i.rejected }}</td><td>{% for u in i.urls %}<a href="{{ u }}">{{ u }}</a> {% endfor %}</td></tr>{% endfor %}
</table></details>

<footer>
  <p>Run date {{ run_date }}. Price-rise scores are an early estimate built from satellite built-up growth, planned infrastructure, rent trends and pricing against the area; they are not a forecast.</p>
  {% if skipped_sites %}<p>Sites skipped this run (blocked, CAPTCHA or login wall): {{ skipped_sites|join(", ") }}.</p>{% endif %}
  {% if notes %}<p>Run notes: {{ notes|join(" · ") }}</p>{% endif %}
  <p><strong>Not financial advice.</strong> This report ranks public listings by a fixed formula. Verify title, approvals, WBRERA registration and the land record yourself, and take advice from a qualified professional before you commit money.</p>
</footer>
</main></body></html>
```
