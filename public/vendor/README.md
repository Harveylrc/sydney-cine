# Vendored libraries (B52)

Served from our own site; nothing is loaded from a CDN. Unchanged copies of the
published npm packages (`npm pack`), pinned:

| Folder | Package | Files | Licence |
|---|---|---|---|
| `maplibre-gl-6.18.0/` | maplibre-gl 6.18.0 (2026-11-11) | `dist/maplibre-gl.mjs`, `-worker.mjs`, `-shared.mjs`, `.css` | BSD-3-Clause, `LICENSE.txt` |
| `pmtiles-4.5.0/` | pmtiles 4.5.0 (2026-08-10) | `dist/pmtiles.js` | BSD-3-Clause, `LICENSE.txt` (from github.com/protomaps/PMTiles) |

To upgrade: `npm pack <name>@<version>`, copy the same files into a new versioned
folder, point `public/map/index.html` at it, delete the old folder.
