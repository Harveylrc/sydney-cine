# Brief 4 (B93): dark mode, the Version 11 look

Written in the planning chat, Wed 23 Dec 2026. Harvey asked for it, saw all 18 screens, and decided it follows each visitor's device.

**This is a brief, not a task list.** It says what must be true at the end and how you prove it; you decide the steps. Use the next free number in TASKS.md (B93 when this was written). Put dark mode into SPEC.md first, then record it in DECISIONS.md. If something is Harvey's to decide, write it under DECISIONS Open, take the option closest to the pictures and keep going.

`screens/` holds the 18 dark screens at double size (desktop 1440 × 900, phone 390 × 844). They are the Version 10 mock-ups recoloured, so the same stand-ins apply: grey posters, sample films, counts and dates, the picture of a map, the letters (not Apple's font), and the arrows and map label sizes you already settled in B92. **For layout, the live site is right; for colour, this brief and the pictures.**

## Outcome

A visitor whose device is set to dark sees the whole site dark: Showings, Map, About, every cinema's and film's page, and page-not-found. A visitor whose device is set to light, or not set, sees exactly what is there today. There is no switch on the site and nothing is stored. If the device changes while the page is open, the site changes with it, without a reload.

## The colours

Only colours change. Layout, type, spacing, corners and icons stay as they are. The light values do not change. The dark ones are modelled on superlogical.com/rex, whose light text colour is the same as ours.

| In `site.css` | Dark |
|---|---|
| `--page`, `--map-land` | `#10120F` |
| `--box`, `--map-sea` | `#191B18` |
| `--ink` | `#ECECEA` |
| `--ink-62`, `--ink-30`, `--map-region` | the dark `--ink` at the same strengths: 62%, 30%, 30% |
| `--line` | dark ink at 15% |
| `--field-line`, `--card-line` | dark ink at 12% |
| `--dim` | black at 50% |
| `--shadow` | `0 0 0 1px` dark ink at 12%, then `0 8px 32px` black at 50% |
| `--map-road-10`, `--map-road-5` | `#262825`, `#1B1D1A` |
| `--blue`, `--yellow` | unchanged |

The rule: *the page is near-black, things that sit on it are a little lighter, things that pop out over it are near-black again with a thin line around them* (shadows hardly show on dark). The "Show N films" button turns light with dark words by itself, as it uses `--ink` and `--page`. The drawn title takes the dark ink. Posters, the favicon and the sharing picture do not change. A poster that has not loaded, or a film without one, shows a quiet dark block, never a light one.

The browser's own parts follow too: the bar around the page on phones, the page behind when it is pulled past its end, the text cursor, and any colours the browser fills into the Letterboxd field.

## Done when

Prove each line yourself; put the evidence in LOG.md.

1. **It matches the pictures.** Your own screenshots of the 18 states with the device set to dark, beside `screens/` and looked at; colours measured in the running page equal the table. Save them in `design/v11/built/`.
2. **Light is untouched.** The same 18 states with the device set to light are the same, pixel for pixel, before and after (same data and clock).
3. **Every page has it:** `/`, `/map`, `/about`, five cinema pages, five film pages, page-not-found, at both sizes. States the pictures do not show are looked at too: a film's name being typed with its suggestions, stars chosen, regions chosen, Letterboxd connected and in error, no films found, the pager, a cinema we cannot list, keyboard focus.
4. **No flash of light** on a dark device: on a slow connection the first thing painted is already dark, on `/`, `/map`, a cinema's page and a film's page.
5. **It changes live:** switching the device while a film is open, while Filters is open, and while a cinema's card is open on the Map changes every colour, the map's land, sea and roads included, and loses nothing the visitor had open, chosen or moved.
6. **Easy to read:** ordinary and grey text reach at least 4.5 to 1 on both dark backgrounds; the light mode's recorded exception for blue is not needed here (about 5 to 1).
7. **One list of colours:** the dark values sit together in one place next to the light ones; no colour is written anywhere else; a test fails if a colour in the light list has neither a dark value nor a note that it stays the same.
8. **Speed:** same method as `design/perf-2026-12.md`. Films readable and the map drawn no later than now, within 50 ms or 10%; say what the page grew by.
9. **Papers:** SPEC, README, CLAUDE.md, TASKS and DECISIONS say how it works; `make check` passes.
10. **Published once,** then the live site checked as in 1 to 3. Give Harvey the one command that takes dark mode off again.

## For DECISIONS.md, under Made

- 2026-12-23 **v4.1: dark mode (Harvey, from mock-ups).** The site follows the visitor's device setting; no switch, nothing stored. Same layout as v4, colours only, modelled on superlogical.com/rex. `design/v11/` is the source of truth for the dark colours. Blue and yellow are the same in both.

## Yours (Harvey)

1. **Your phone and your Mac set to dark, five minutes each,** with the real posters: does it look like Version 11? Try the Map as well.
2. **Set the phone back to light with the site open:** does it change over cleanly?

## Not in this brief

A light/dark switch, any change to light mode, layout, type or icons, a dark favicon, and the nightly run.

## Afterwards

The planning chat checks the live site in both modes, on both sizes.
