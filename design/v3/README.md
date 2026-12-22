# design/v3 — the v3 design (2026-11-28)

**No longer the site's design.** Since 2026-12-22 (v4) the look is `design/v10/`; start with its BRIEF.md. Kept for the record and for the favicon artwork, which is still used.

- `mock.html` — Harvey's design canvas, saved as one file. Open it in a browser to SEE every frame (phone and desktop).
- `frames/` — the same frames as plain HTML with inline styles, one file each, for READING exact sizes, colours, spacing and markup. They do not render on their own: the `{{...}}` placeholders are filled by the small script at the bottom of each file, which also holds the styles that change with state (selected tab, open button, region buttons, dots). Films, sessions, counts and map positions in them are sample data.

Phone frames are 390 px wide, desktop frames 1440 px.

| Page | Phone | Desktop |
|---|---|---|
| About | `phone-about.html` | `desktop-about.html` |
| Showings, closed | `phone-showings.html` | `desktop-showings.html` |
| Showings, a film open | `phone-showings-times-open.html` | `desktop-showings-times-open.html` |
| Showings, View menu | `phone-showings-view-open.html` | `desktop-showings-view-open.html` |
| Showings, Sort menu | `phone-showings-sort-open.html` | `desktop-showings-sort-open.html` |
| Showings, Filters | `phone-showings-filters-open.html` | `desktop-showings-filters-open.html` |
| Map | `phone-map.html` | `desktop-map.html` |

**When a frame and DECISIONS.md disagree, DECISIONS.md wins.** The known differences (DECISIONS 2026-11-28):
poster 60x90 not 60x84; every button has 10px corners (frames show 14px on the About buttons and the map card button);
the Filters button reads "Filters | 2" when filters are on; runtime joins the details line only when a row is open;
unpublished days keep their grey dot and the Wednesday note; the map is a real, zoomable OpenStreetMap-based map
(the coastline in the frames is a hand-drawn stand-in: use the frames for colours, dots, labels and the card only).
