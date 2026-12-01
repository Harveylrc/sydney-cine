# Vendored libraries (B52)

Served from our own site; nothing is loaded from a CDN. Unchanged copies of the
published npm packages (`npm pack`), pinned:

| Folder | Package | Files | Licence |
|---|---|---|---|
| `maplibre-gl-6.18.0/` | maplibre-gl 6.18.0 (2026-11-11) | `dist/maplibre-gl.mjs`, `-worker.mjs`, `-shared.mjs` (kept with the package; the page never loads it), `.css` | BSD-3-Clause, `LICENSE.txt` |

To upgrade: `npm pack <name>@<version>`, copy the same files into a new versioned
folder, point `public/index.html` at it (`MAPLIBRE_JS`, `MAPLIBRE_CSS` and the map test), delete the old folder. (The PMTiles reader left in B77: the map is small tile files.)
