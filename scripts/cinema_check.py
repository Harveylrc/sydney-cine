"""Write design/v3/cinema-check.html: every cinema in venues.yaml with its suburb,
region, website and a link to its coordinate on openstreetmap.org, for Harvey's
spot-check (B51). Not deployed. Run: .venv/bin/python -m scripts.cinema_check"""

import html
from pathlib import Path

from export import load_venues

OUT = Path(__file__).resolve().parent.parent / "design" / "v3" / "cinema-check.html"


def osm_link(lat: float, lon: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon}"


def build() -> str:
    venues = sorted(load_venues().values(), key=lambda v: v["name"].casefold())
    rows = []
    for v in venues:
        lat, lon = v["at"]
        e = html.escape
        rows.append(
            "<tr>"
            f"<td>{e(v['name'])}{' <em>(closed)</em>' if v.get('closed') else ''}</td>"
            f"<td>{e(v['suburb'])}</td>"
            f"<td>{e(' / '.join(v['regions']))}</td>"
            f'<td><a href="{e(v["website"])}" target="_blank" rel="noopener">website</a></td>'
            f'<td><a href="{e(osm_link(lat, lon))}" target="_blank" rel="noopener">'
            f"{lat}, {lon}</a></td>"
            "</tr>"
        )
    open_count = sum(not v.get("closed") for v in venues)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Cinema check</title>
<style>
body{{font:15px/1.5 system-ui,sans-serif;margin:24px;color:#181D16}}
table{{border-collapse:collapse}}
th,td{{text-align:left;padding:6px 14px 6px 0;border-bottom:1px solid #ddd}}
</style>
</head>
<body>
<h1>Cinema check (B51)</h1>
<p>{len(venues)} cinemas, {open_count} open. The map link shows a pin at the coordinate
the site uses: it should sit on the cinema's building.</p>
<table>
<thead><tr><th>Cinema</th><th>Suburb</th><th>Region</th><th>Website</th><th>Map</th></tr></thead>
<tbody>
{chr(10).join(rows)}
</tbody>
</table>
</body>
</html>
"""


if __name__ == "__main__":
    OUT.write_text(build(), encoding="utf-8")
    print(f"Wrote {OUT}")
