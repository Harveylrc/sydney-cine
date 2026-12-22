# Brief 3 (B92): the Version 10 look

Written in the planning chat, Tue 22 Dec 2026, from mock-ups Harvey approved. One brief, one paste, one publish.

**This is a brief, not a task list.** It says what must be true at the end and how you prove it; you decide the steps. It is about the look, so the numbers here are exact. Use the next free number in TASKS.md (B92 when this was written). Put the change into SPEC.md first (CLAUDE.md: nothing is built that is not in SPEC), then record it in DECISIONS.md. If something is Harvey's to decide, write it under DECISIONS Open, take the option closest to the pictures and keep going. List what he must do once, at the end, in plain steps.

## What is in this folder

- `screens/`: the 18 approved screens at double size (desktop 1440 × 900, phone 390 × 844), plus the icons. **This is what the site must look like.**
- `previews/`: the same screens as web pages, to measure spacing, sizes and colours. The phone ones work: tap the menu, the arrows, the Sort options, a film, the map card. They are mock-ups: copy the look and measurements, not their code.
- `wordmark.svg`: the site's name as a drawing (8 KB, 2.9 KB compressed). Harvey's artwork: use the shape exactly as drawn.

If these disagree: this brief first, then `screens/`, then `previews/`, then `design/v3/`.

**Only mock-up stand-ins, do not copy:** grey poster blocks (the real posters stay), the sample films, counts, dates and dot positions, the missing "Movies shown per page" line (it stays as it is, in the new type and colours), the pictures used as maps, and the letters in the pictures (they were drawn without Apple's font).

## Outcome

The whole site wears the Version 10 look on desktop and phone: Showings, Map, About, every cinema's page, every film's page and the page-not-found page. What the site does stays the same, apart from what is written here.

## The look

**1. Colours.** One rule: *the page is soft white, things that sit on it are grey, things that pop out over it are soft white again.*

| Use | Value |
|---|---|
| Page, header, pop-outs (menus, Filters, an open film's times, the Map's cinema card, the phone menu) | `#FCFCFB` |
| View / Filters / Sort, the film box, fields and buttons inside pop-outs | `#F3F3F1` |
| Text, and the "Show N films" button (with `#FCFCFB` text) | `#181D16` |
| Secondary text | ink at 62% |
| Lines | ink at 13% |
| Border on fields and buttons inside pop-outs | ink at 10% |
| Blue, yellow | `#3F8EF7`, `#F8D748`, unchanged |

No pure white anywhere (the favicon keeps its own colours). The blue rule (DECISIONS v3.1 (16)) stays: an open button has a blue 1px border and blue text. View, Filters and Sort have no visible border when closed, and no shadow. The film box has no border or shadow. Pop-outs have no border and the shadow `0 8px 32px` ink at 16%; an open film's times have neither. The cinema card has a 1px border of ink at 8% and no shadow. On the Map, land is the page colour and sea is the box grey; roads keep the same ink strengths, remixed for the new land colour.

**2. Type.** The visitor's own system font: `-apple-system, BlinkMacSystemFont, system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif`. Inter is no longer used or downloaded. One weight (400), normal letter spacing (the Map's region names keep theirs). Three sizes only:

- **18px on 24px:** box and panel headings, the cinema's name on its card, the phone menu's words.
- **16px on 24px:** header links, buttons, fields, menu options, film names, day tabs, times, About.
- **14px on 20px:** film details, counts, notes, labels, tags, the pager.

If the pager does not fit on one line on a 320px phone, tighten its gaps, not its size.

**3. Header.** The same on every page: 56px tall plus a 1px line running edge to edge. It scrolls away with the page, as now.
- *Desktop (900px and wider):* the wordmark at the left, 27px tall as drawn (269px wide), its left edge on the column's left edge. Showings, Map, About at the right, 24px apart, ending on the column's right edge. The current page is blue with **no underline**.
- *Phone:* the wordmark at the left at the same size, 16px from the edge. At the right a two-line menu icon, 22px, in a 44px tap area, its right edge 16px from the screen's edge. It opens a panel under the header: Showings, Map, About, 48px rows. The page behind dims with ink at 18%. Tapping a word, the ✕, the dimmed page or pressing Esc closes it; keyboard focus goes into it and returns to the button.
- The wordmark shrinks only if the screen is too narrow for it (320px must still work). It links to Showings, and is read aloud as "Sydney Cinema Guide". It must be there at first paint, not pop in.
- *On the Map* the header has no background: the map, its roads included, runs behind it. When the Map opens, no cinema's dot sits behind the wordmark, the links or the menu icon, on any common screen size.

**4. Layout.**
- Column 1120px wide on desktop (880px now); side margins at least 32px on desktop, 16px on phones.
- **12px** between the header line and the buttons, the buttons and the box, the box's edge and its contents, and above and below each poster.
- Buttons 44px tall, 16px padding at the sides, 8px apart.
- Corners: 8px on buttons, fields and an open film's times; 12px on the film box, pop-outs and the card; 4px on posters. Posters stay 60 × 90.
- Box heading: 8px above and below the line under it, 8px above the Wednesday note.

**5. Filters.** *Desktop:* 640px panel; 16px padding, 16px between every section and between columns, 8px from a label to its field; otherwise laid out as in `desktop-filters-open`. *Phone:* the compact layout as now, 12px padding, 8px between fields. Everything Filters does today stays, including the Letterboxd states the pictures do not show.

**6. An open film's times.** A soft-white box inside the grey film box. **The dot on a day's tab ("Fri 25 •") never shows, nor does the Wednesday sentence inside this box**, nor the hidden words read aloud with the dot. The note under the box title stays, with the rule it has now. On a film's own page the whole day still shows without scrolling (B91).

**7. Lists that scroll end half-way through a row**, so people can see there is more: an open film's times, the cinema card's films, and any menu that has to scroll. The last visible row is cut through its words. A list that fits is shown whole. This holds at every window height, not only the ones in the pictures.

**8. The Map's card.** *Desktop:* 380px wide, 12px below the header line and 12px from the right edge. *Phone:* 16px from the sides, 12px from the bottom. Opening a card never leaves the chosen cinema's dot hidden behind it.

**9. About.** The text column is 560px, placed as in the pictures. "Updated every night at 3 am, Sydney time" and its dot go. The copy, exactly:

> Sydney Cinema Guide lets you see which movies are on, and where, all across the city.
>
> The site includes screeners of all sizes, from independents to clubs and collectives, in hopes to bring light to the great cinema that the city has on offer every day.
>
> We want to help support the community, from newcomers who want to explore films and places they haven’t seen before, and for those that have been a part of the community, but have been missing a tool where they can see what’s on, all in one place.

**10. Icons turn into each other** instead of swapping, on desktop and phone (method: benji.org/morphing-icons-with-claude). Every icon is the same three lines on a 14 × 14 grid; a spare line shrinks to a point and is not drawn; the same shape facing the other way rotates.

| Where | From → to |
|---|---|
| Phone menu button | two lines ↔ ✕ |
| View, Filters, Sort, Date, Region, every film row | arrow down ↔ up |
| Menu options | the tick draws in and out |
| A cinema's card, and the desktop Filters panel, opening | the ✕ draws in |
| "All showings at this cinema" | arrow → tick, then Showings opens (about 0.4 s in all) |

The shapes, as `[x1, y1, x2, y2]` for the three lines, then the rotation about the centre:

```js
const o = [7, 7, 7, 7]; // a spare line, shrunk to a point
none:  [o, o, o, 0]
menu:  [[1.8, 4.9, 12.2, 4.9], o, [1.8, 9.1, 12.2, 9.1], 0]
cross: [[3, 3, 11, 11], o, [3, 11, 11, 3], 0]
down:  [[3.3, 5.2, 7, 8.9], [7, 8.9, 10.7, 5.2], o, 0]   // up: the same with 180
check: [[11.4, 3.8, 11.4, 3.8], [5.6, 10.4, 11.4, 3.8], [2.6, 7.4, 5.6, 10.4], 0]
arrow: [[8, 3, 12, 7], [2, 7, 12, 7], [8, 11, 12, 7], 0]
```

300 ms, slow at both ends (`p < .5 ? 4p³ : 1 − (−2p + 2)³ / 2`). Pressed again half-way, it turns back from where it is. Round line ends; line 1.25 on this grid at 16px, 1.05 for the 22px menu icon, 1.15 for the card's 18px ✕. No animation when the visitor's device asks for reduced motion, and then no wait on "All showings" either. Opening that link in a new tab works as usual. The first screen never waits for any of this.

## Done when

Prove each line yourself; put the evidence in LOG.md.

1. **It matches the pictures.** Your own screenshots of all 18 states, at the same two sizes, laid beside `screens/` and looked at. Then measured by program in the running page: colours, type sizes, header height, column width, gaps, padding, corners and button heights equal the numbers above, within 1px. Save the screenshots in `design/v10/built/`.
2. **Every page has it:** `/`, `/map`, `/about`, five cinema pages, five film pages and page-not-found, on both sizes. Nothing scrolls sideways at 320, 390, 768, 900, 1024 and 1440px wide.
3. **Nothing old is left:** no `#FFFFFF`, no `#F5F5F4`, no Inter in the styles, no font file requested or kept in `public/`, no unused styles from the old header, the dot or the "Updated" line. Every colour still comes from the list at the top of `site.css`.
4. **Half a row:** at window heights from 560 to 1200px in 40px steps, on both widths, each list in part 7 that scrolls ends with between 35% and 65% of its last row showing. A film's own page does not scroll inside.
5. **No dot and no inner sentence** on any day, checked with data where next week is not fully published; the note under the box title still follows its rule.
6. **The Map:** at 1440 × 900, 1280 × 720, 1920 × 1080, 390 × 844, 375 × 667 and 320 × 568, no dot is behind the header's words or icon when it opens; for every cinema, opening its card leaves its dot in view.
7. **Icons:** each pair in the table filmed or stepped through; quick double presses end on the right icon; reduced motion shows the end state at once.
8. **What worked still works:** addresses, Back and Forward, refresh, old links, filters, dates, the Letterboxd connection and booking links. With a keyboard only: everything reachable, focus ring visible, Esc closes what is open. No console errors.
9. **Speed:** same method as `design/perf-2026-12.md`, before and after, for a phone's first visit to `/`, a cinema's page and a film's page. Films readable no later than now; say the page's compressed size and what dropping Inter saved. If a number is worse by more than 50 ms or 10%, fix it before publishing.
10. **Tests and papers:** tests that expect the old look are changed to expect this one, not deleted; `make check` passes; SPEC, README, CLAUDE.md, TASKS and `design/v3/README.md` say that `design/v10/` is now the design.
11. **Published once.** Build all of it on one branch, or several joined before publishing, so visitors never see it half done. Then check the live site as in 1 and 2. Give Harvey the one command that puts the old look back.

## For DECISIONS.md, under Made

- 2026-12-22 **v4: the Version 10 look (Harvey, from mock-ups).** `design/v10/` is the source of truth; its BRIEF.md has the rules. Supersedes, for the look: v3 (2)'s font, colours and sizes; the header of v3 (1) and v3.1 (Inter 26px, blue underline, inset rule); the 880px column of v3 (3); "The site still shows no logo" in v3 (13) and (14), as the header now has the drawn wordmark; the About copy and "Updated" line of v3 (4); 2026-12-01 "Map dots and the header: no change", for the view the Map opens on; and the dot and inside-the-box parts of 2026-11-28 "Wednesday note and dot inside the times box" and 2026-11-01 "Wednesday note and tab dots stay". Kept: one weight, the rule for blue, lines divide films, the note under the box title, the favicon.

## Yours (Harvey)

1. **Your Mac and your phone, five minutes each:** does it look like Version 10? You will see Apple's own font for the first time, as the pictures could not show it.
2. **"All showings at this cinema":** is the arrow turning into a tick worth the short wait? If not, say so and it goes.

## Not in this brief

New features, any change to what is listed or how it is sorted, dark mode, the favicon, credits, search or social wording, and the nightly run's checks.

## Afterwards

The planning chat checks the live site against the pictures on both sizes, the speed figures, and ten pages picked at random.
