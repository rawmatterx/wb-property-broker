# Components

No component library. Stack: Python + Jinja2 rendering ONE static, self-contained HTML file (inline <style>, no JS, no framework, no CSS files, no Tailwind). Output must stay a single offline file (opened from disk, printed, emailed).

Shared UI primitives, all defined in `src/pb/templates/report.html.j2`:
- Grade badge `.g.gA/.gB/.gC/.gD` (A green, B blue, C amber, D red)
- Data table (`table`, `th`, `td.num` right-aligned tabular numbers)
- Listing card `.card` with `.cols` grid: Scores (bars `.bar>span`), Why/Risks lists, Money `dl`
- Land-record warning box `.land`, run-notes box `.notes`, `details` for rejected, `footer` disclaimer

Full source: see theme.md Part 2 (the whole template).
