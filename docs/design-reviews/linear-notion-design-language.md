# Linear and Notion design-language study (for Pandan)

Method: headless Chromium via the Playwright npm package already in the repo's `frontend/node_modules`. Public pages only, no logins, no challenge bypass. Run on 2026-12-29. The raw JSON dumps and capture scripts were not committed.
No logos, icons, font files or copy were downloaded for reuse. Screenshots are for reference only.

Legend: **[M]** = measured from computed style or CSS custom property. **[I]** = inferred from a screenshot.

## 0. Limits (read first)

- **Neither marketing site has a prefers-color-scheme dark variant.** Dark-scheme captures of linear.app and notion.com are pixel-identical to light. Linear's marketing pages are always dark (`#08090a`) and its docs have a manual theme toggle, so I measured both palettes there. Notion's marketing site is light-only, so **I have no measured Notion dark palette**.
- `linear.app/features` redirects to `/`, and notion.com `/product` renders the home page. Those duplicate captures were deleted.
- The Linear home hero sidebar/issue view is a **live DOM mockup**, so its sizes are measured [M]. The Linear docs product images (list rows, issue/view properties) are rasters, so their sizes are [I].
- **Notion's real app sidebar could not be measured.** A public `notion.site` page loaded once (sidebar element 240px wide [M], collapsed behind a hamburger) and then every later request, plus two other creator pages, hit a Cloudflare "Just a moment" challenge. I stopped there and did not try to get around it. Notion sidebar anatomy below comes from the official help-center screenshots (a raster, so [I]).
- Fonts: both use licensed/proprietary stacks. Tokens below name the stacks, not files.

## 1. Measured tokens

### 1a. Linear (linear.app + docs)

**Colour (CSS custom properties [M], docs page, theme toggled)**

| Role | Dark | Light |
|---|---|---|
| bg primary | `#08090a` | `#ffffff` |
| bg secondary | `#1c1c1f` | `#f9f8f9` |
| bg tertiary | `#232326` | `#f4f2f4` |
| border primary | `#23252a` | `#e9e8ea` |
| border secondary | `#34343a` | `#e4e2e4` |
| line primary / secondary | `#37393a` / `#202122` | `#d4d4d6` / `#eaeaeb` |
| text primary | `#f7f8f8` | `#282a30` |
| text secondary | `#d0d6e0` | `#3c4149` |
| text tertiary | `#8a8f98` | `#6f6e77` |
| text quaternary | `#62666d` | `#86848d` |
| accent (links, focus) | `#7170ff` | `#7170ff` |
| brand bg (primary fill) | `#5e6ad2` | `#7070ff` |

Status hues [M]: blue `#4ea7fc`, red `#eb5757`, green `#27a644`, orange `#fc7840`, yellow `#f0bf00`, indigo `#5e6ad2`, teal `#00b8cc`.
Interaction tints [M]: selected/hover on dark = `rgba(255,255,255,0.05)` (selected sidebar row, selected tab), nav-link hover `rgba(255,255,255,0.08)`.

**Type [M]**

- Family: `"Inter Variable", "SF Pro Display", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Oxygen, Ubuntu, Cantarell, "Open Sans", "Helvetica Neue", sans-serif`. Mono `"Berkeley Mono", ui-monospace, "SF Mono", Menlo`. Serif display `"Tiempos Headline"` (Method page only). OpenType features `cv01, ss03`.
- Weights are variable-font values: 300 / 400 / **510 (medium)** / **590 (semibold)** / 680 (bold). They do not use 500/600.
- Scale (size / line-height / letter-spacing):

| Token | px | lh | ls |
|---|---|---|---|
| tiny | 10 | 1.5 | -0.015em |
| micro | 12 | 1.4 | 0 |
| mini | 13 | 1.5 | -0.01em |
| small | 14 | 1.5 (21px) | -0.013em |
| regular | 15 | 1.6 (24px in docs) | -0.011em |
| large | 17 | 1.6 | 0 |
| title3 / h2 docs | 20 / 24 | 1.33 | -0.288px at 24 |
| h3 marketing | 24 | 32px | normal |
| h2 marketing | 32 | 40px | -0.16px |
| h1 marketing | 44 | 44px | -0.44px (590) |
| docs h1 | 40 | 44px | -0.88px (590) |

- App-density values seen in the mockup: sidebar items 13px/400, section headings 12px/400, title 13px/510.
- Docs prose: 15px/24px, colour text-secondary, measure 650px; docs sidebar item 14px/510, heading 12px/510.

**Radii [M]**: 4, 6, 8, 12, 16, 24, 32, 9999 (pill), 50% (`--radius-*`). Sidebar row 6; docs nav row 8; selected tab 8; mockup frame 20; inline chip .35em.
**Borders**: hairline 1px (`--border-hairline`), `#23252a` dark. Docs cards: 1px border, bg `#0e0f10`-ish [I].
**Shadows [M]**: the tokens `--shadow-tiny/low/medium/high` are all `none`. Linear's depth comes from borders and tonal surfaces. The only shadows found are on the pill buttons (a faint 1px inset ring + soft drop).
**Buttons [M]**: pills (9999px). Hero CTA 40px tall, 0/16px padding, 15px/510. Header CTA and nav links 32px tall, 0/12px padding, 13px. Primary fill `#e5e5e6` on dark, hover `#ffffff`. Secondary `rgba(255,255,255,.05)` with inset 1px ring, hover `#191a1b`. Transition 0.16s (nav links 0.1s) `cubic-bezier(.25,.46,.45,.94)`.
**Links [M]**: docs body links same colour as text (`#f7f8f8`), no underline. Sidebar link rest `#8a8f98`, hover `#d0d6e0`, instant (0s).
**Layout [M]**: header 72px; page max 1024px; homepage max 1344px + 46px gutters; prose max 624px (650px docs column); page inline padding 24px; 12-col grid; docs left nav 279px wide.
**Spacing**: no named scale in the vars. Values observed: 4 / 6 / 8 / 12 / 16 / 24 / 32 / 64 (page block padding 64) [M].
**Row heights [M]**: sidebar 28px; docs nav 32px; tab/chip ~28px; app header bar 28-32px.
**Focus ring [M]**: 1px wide.

### 1b. Notion (notion.com + help center)

**Colour [M]** (the `--tatami-color-*` palette on notion.com, light only)

- Text: `rgba(0,0,0,0.95)` primary, `rgba(0,0,0,0.898)` body paragraphs, `oklch(0.2928 0.0018 106.84)` (about `#31302e`) for section headings. Page bg `#ffffff`.
- Warm neutral ramp: 100 `#f9f9f8`, 200 `#f6f5f4`, 300 `#dfdcd9`, 400 `#a39e98`, 500 `#78736f`, 600 `#615d59`, 700 `#494744`, 800 `#31302e`, 900 `#191918`. The neutrals lean warm (yellow-brown undertone), not blue-grey.
- Hover fill on header pills = `#f6f5f4` (gray-200). Primary button = solid `#000`, hover `rgba(0,0,0,.75)`.
- Accent blue 500 `#097fe8`, 600 `#0075de` (link/CTA blue), `#2383e2` (app blue). Others: red `#f64932`, orange `#ff6d00`, yellow `#ffb110`, green `#1aae39`, teal `#2a9d99`, purple `#9849e8`, pink `#ff64c8`, brown `#9c7054`. Each hue has 100-900 stops (100 = tint bg, 600-700 = text on tint).

**Type [M]**

- Body: `NotionInter, Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, ...`. Display: `"Die Grotesk"` for the hero h1/paragraphs; section headings fall back to `system-ui` stack (weights 700-750).
- Weights use variable values: 420 regular, 520 medium, 620 semibold, 680 bold.
- Marketing: h1 80/80 w500; h2 40/48 w750; h3 32/40 w700; lead paragraph 18/28; nav/button 14/20 w420; hero CTA 16 w500.
- Token scale (rem): 12, 13, 14, 15, 16, 18, 20, 22, 24, 26, 32, 40, 42, 54, 64, 76, 80, 96. Line heights step 16, 20, 20, 24, 28, 28, 28, 30, 32, 40, 48...
- Tracking tightens with size: ~0 up to 16px, -0.125px at 18-20, -0.625px (22), -1px (32), -1.5px (42 help h1), up to -4px at 80.
- Help article: h1 42/48 w700 ls -1.5px; h2 20/30; body 16/24; measure 804px column.

**Radii [M]**: 0, 4, 5, 6, 8, 10, 12, 14, 16, round (`--tatami-border-radius-*`). Buttons and header pills are fully round; cards/mockup frames 12-16.
**Shadows [M]**: very light, layered. `shadow-100: 0 .7px 1.5px #00000004, 0 3px 9px #00000008`. `shadow-200` and `shadow-300` are similar but smaller (all under 4% black).
**Borders [M]**: 1px (`--tatami-border-width-1`), 2px max. Border colour on cards was not extracted separately; screenshots show about `rgba(0,0,0,.1)` [I].
**Buttons [M]**: pill (radius 9999). Hero CTA 44px tall, 6/23px padding, 16px/500. Header pill 32px tall, 2-4/12px padding, 14px/420-500. Transition 0.15s ease-out.
**Links**: marketing nav links have no underline; hover = gray-200 pill background. Help-article links 18/28, colour `#111`.
**Layout [M]**: header 64px; content max 78.25rem (1252px) and 84rem (1344px); narrow column 60rem (960px); help column ~804px.
**Spacing scale [M]**: 0, 4, 8, 12, 16, 20, 24, 28, 30, 32, 36, 40, 44, 48, 52, 56, 64, 72, 80, 96, 100, 120, 128, 160.

## 2. Sidebar anatomy

### 2a. Linear (hero mockup is real DOM, so measured [M])

- **Width** 240px sidebar column [M]. Outer container 288px on large screens (240 plus a 48px icon rail, which is 40px-wide buttons) [M]. A `railOnSmallScreens` class means it collapses to the rail when narrow.
- **Header** row 28px tall, padding 0 12px 0 20px, title 13px/510 `#d0d6e0`, 14px icon, "..." and "+" icon buttons (circular, about 28px) right-aligned [M].
- **Item row**: 28px tall, 216px wide inside 12px side margins, padding 0 8px, gap 6px, radius 6px, 14px icon, label 13px/400 `#8a8f98` [M].
- **Selected row**: bg `rgba(255,255,255,0.05)`, label `#f7f8f8` [M]. Hover is the same tint [I].
- **Section heading** ("Favorites", "Workspace", "Your teams"): a 28px button row, 12px/400 `#8a8f98`, 16px disclosure caret after the label (collapsible, caret rotates), gap 4px [M]. Vertical rhythm: sections separated by about 20px of space (28px row pitch, headings 48px below the last item) [M].
- **Nested**: team entries show a leading coloured team glyph and indent about 16px; children get a thin tree line [I].
- **Icons**: 14px (items), 16px (headings, team icon) [M]; monochrome, line style, colour inherits text-tertiary [I].
- **Badges** (the "Beta" tag in the Workbench card): 11px text, 2/6px padding, radius 4, tinted fill with matching text [I]. Docs sidebar: bottom-pinned secondary group separated by a 1px border [I].
- Content-area chrome: tab pills 28px tall, radius 8, selected `rgba(255,255,255,.05)` with a 1px ring [M]; property chips (status, priority, assignee) are pill-shaped, 13px, with a 14px glyph in front [M].
- Docs sidebar (a second sample [M]): 279px, rows 32px, radius 8, 14px/510, section heading 28px, 12px/510, nested children use a 1px vertical guide.

### 2b. Notion (help-center screenshots, so [I] unless marked)

- **Width** 240px was measured on a public page [M]; in the help screenshots the sidebar is about 25% of the window [I].
- **Top block**: workspace switcher (emoji or glyph + name + chevron, about 14px/500) with a compose icon at right [I]. Below it four utility rows: Search, Home, Inbox, Settings, each icon 20px at 14px text, rows about 28px [I].
- **Section label** ("Private", "Shared", "Teamspaces", "Favorites"): about 12px, colour gray-400/500 `#a39e98`/`#78736f`, regular weight, not uppercase. "..." and "+" appear on hover at the right [I].
- **Page rows**: emoji or icon (about 20px) + title 14px, about 28px high, no dividers, small radius (about 4-6px) on hover/selected [I]. The **selected row** is a slightly darker neutral fill on the grey sidebar (about `#efedea` on `#f7f6f3`); hover is a lighter version of the same [I]. The sidebar background itself is a warm off-white one step from the page's white [I].
- **Collapse**: a double-chevron button at the top of the sidebar; collapsed, it floats as an overlay on hover. The panel is resizable by dragging its edge [I, from the help text].
- **Badges**: "New" is a 10-11px text pill with a pale blue fill and blue text (seen in the marketing slash-menu mockup) [I]. Page tree uses disclosure triangles that appear on hover [I].
- **No divider line** between sidebar and page in the screenshots; separation is tonal [I].

## 3. List rows, status icons, issue view

### Linear (raster docs images, so [I])
- **Issue list row**: about 40px high (about 36-44 depending on display option) with the order: priority icon (square glyph, red/orange for urgent), muted identifier (`ENG-321`, grey, 13px), status icon (circle with progress fill, coloured per state), title (13-14px, primary text, truncates), then right-aligned label dots/chips, project, a count, assignee avatar (about 18-20px) and a date (muted, small).
- **Group header** row: full-width bar, slightly lighter tonal fill than the list, status icon + name + muted count + "+" button on the right. Row separator is a hairline.
- **Status icons**: 14px circles. Backlog dashed, todo empty, in progress half-filled yellow, done filled check in indigo (progress ring in green for QA states) [I].
- **Issue / detail properties column**: right panel, about 300px wide, label column in muted 13px at about 90px width, value column with a 20px avatar or glyph + 14px text; rows about 40px apart, groups separated by 1px hairlines; tabs ("Overview / Insights") as 2-pill segmented control; "Display" and "Notifications" are bordered buttons with 14px icon + chevron [I].
- Hero mockup issue meta line: status (In Progress), priority (High), assignee as 13px inline pills with 14px icons [M from DOM].

### Notion (help-center raster [I])
- Database table row about 30px tall with 1px bottom hairlines in light grey and a column divider; header row "Aa Name" with 14px muted icon; "+ New page" as a ghost row at 50% grey. Primary "New" button is blue `#2383e2`, about 30px tall, radius 4-6, with a split chevron. View tabs are pills (about 28px, rounded, grey fill when selected). Page title in-app is 40px bold.

## 4. What to adopt in Pandan

Constraints: teal `#0f766e` stays as the accent; sidebar 240px; 13px base; about 28px rows.

1. **Sidebar 240px, items 28px tall, padding 0 8px, gap 6px, radius 6px, 14px line icons, 13px labels.** Linear's numbers match the brief exactly. **[M]**
2. **Selected/hover rows are a translucent tint, not a new colour**: dark `rgba(255,255,255,.05)` selected, `.08` hover. Light equivalent `rgba(0,0,0,.05)` / `.06`. Selected text jumps from tertiary to primary. **[M dark; light is I]**
3. **Three text tones plus one disabled tone.** Linear: primary / secondary / tertiary / quaternary. Light `#282a30 / #3c4149 / #6f6e77 / #86848d`; dark `#f7f8f8 / #d0d6e0 / #8a8f98 / #62666d`. Use as the base neutrals under teal. **[M]**
4. **Surface ladder instead of shadows.** Light `#fff / #f9f8f9 / #f4f2f4`; dark `#08090a / #1c1c1f / #232326`; borders `#e9e8ea` / `#23252a` (1px). Put sidebar on secondary, page on primary, hovered cards on tertiary. Both sites use almost no shadow. **[M]**
5. **Shadow tokens near zero.** Only popovers/menus get one, e.g. Notion's `0 1px 1.5px rgba(0,0,0,.015), 0 3px 9px rgba(0,0,0,.03)` plus a 1px border. **[M]**
6. **Section headings in the sidebar**: 12px/regular (510 in docs), tertiary colour, sentence case (not uppercase), 28px row with a collapse caret and "+/..." revealed on hover. **[M Linear; Notion [I]]**
7. **Type ramp**: 11 / 12 / 13 (base) / 14 / 15 / 17 / 20 / 24 / 32. Line-height 1.5 at 13px (about 20px), 1.6 for prose. Slight negative tracking on larger sizes (-0.01em at 13-15px, -0.02em at 24px+). **[M]**
8. **Two interior weights only: 400 and 510-590.** If using a non-variable fallback font, map to 400/500/600; use 600 only for titles. Linear avoids 500/600 on purpose because its font is variable. **[M]**
9. **Radius scale 4 / 6 / 8 / 12, pills only for chips and buttons-in-headers.** Rows 6, inputs and tabs 8, cards and modals 12, kanban cards 8. **[M]**
10. **Row and control heights: 28px rows, 32px buttons/inputs, 24px chips, 40px list rows with a 1px hairline.** Kanban cards are about 8px apart with 12px inner padding. **[M for 28/32; list/card are I]**
11. **Issue/card row field order**: priority glyph, muted ref (`ENG-14`), status icon, title, then right-aligned labels, assignee avatar (18-20px), date. Ref is 13px muted tabular. **[I]**
12. **Status icons are 14px circles with fill progression** (dashed backlog, empty todo, half in progress, check done) rather than coloured text pills. Colour from a 6-hue set: use Linear's `#4ea7fc #eb5757 #27a644 #fc7840 #f0bf00` and Pandan teal for "in progress"/primary. **[M colours; shapes I]**
13. **Detail panel properties column**: label column about 90px muted, value column with 20px glyph + 14px text, rows about 36-40px apart, groups divided by hairlines; panel about 300px. **[I]**
14. **Interaction motion**: 100-160ms, `cubic-bezier(.25,.46,.45,.94)`; hover on nav links is instant for sidebar (0s) and 0.1s for header pills. Focus ring 1px. **[M]**
15. **Container widths**: prose/description column 624-650px; page max 1024px for settings-style screens. **[M]**
16. **Collapse behaviour**: below a breakpoint, the 240px sidebar reduces to a 48px icon rail (Linear's `railOnSmallScreens`), and Notion offers a double-chevron collapse + hover-overlay. **[M Linear class name only; behaviour I]**

(Items 1-15 are the adoptable set; 16 is optional.)

## 5. Screenshots

Not committed (about 14 MB). Re-capture from the public pages with Playwright if needed; the captures live only in the session scratchpad that produced this study. Original list:

Viewports: 1440x900 light, 390x844 `-phone` (2x), `-dark` = prefers-color-scheme dark (identical to light on these marketing sites, see section 0), `-full` = full page.

Linear
- `linear-home.png`, `linear-home-dark.png`, `linear-home-phone.png`, `linear-home-full.png`
- `linear-home-scroll-{1500,2700,3900,5100,6300,7500}.png` (agent/workbench mockups)
- `linear-mockup-scrolled.png` (sidebar + issue view mockup, live DOM, measured)
- `linear-method.png`, `-dark`, `-phone`, `-full`
- `linear-docs.png`, `-dark`, `-phone`, `-full`, `linear-docs-light-toggled.png` (light palette)
- `linear-docs-creating-issues.png`, `linear-docs-custom-views.png`, `linear-docs-product-image.png`
- `linear-docs-zoom-{1..4}.png` (3x zooms of product rasters: view editor, filters, properties panel)

Notion
- `notion-home.png`, `-dark`, `-phone`, `-full`, `notion-home-scroll-{900,1700,2500,3300}.png`
- `notion-templates.png`, `-dark`, `-phone`, `-full`
- `notion-help.png`, `-dark`, `-phone`, `-full`
- `notion-help-navigate-with-the-sidebar.png`, `...-img{1,2,3}.png` (sidebar zooms, 2x)
- `notion-help-intro-to-databases.png`, `...-img{1,2,3}.png` (table view, 2x)
- `notionsite-1-light.png` (one public template page, sidebar collapsed; the only successful app-renderer load)

Not obtained: Notion app dark mode, Notion app sidebar CSS, a kanban/board-view mockup from either site (neither public site shows one on the pages visited).
