# DESIGN.md: AI Analytics Platform

The app is a working tool for people reading business data, not a marketing page. It should feel calm,
precise and technical, close to Linear, Vercel and Stripe Dashboard, and readable over long sessions.

All values below exist as CSS variables in `frontend/src/index.css`, exposed as Tailwind colours in
`frontend/tailwind.config.ts`. Components use the semantic names (`bg-surface`, `text-ink`,
`border-line` …), never raw hex values, and never `dark:` overrides on individual elements. A theme
switch only swaps variables.

The direction comes from the project's fixed palette ("Frosted aura") and from the user's chosen
background. It was not drawn from a design-reference library, because UXKIN was not connected.

## Theme mode

- Light and dark themes are set with `class="dark"` on `<html>` (light has no class), and `data-theme="light|dark"` and `color-scheme` are set alongside. Tailwind runs with `darkMode: "class"`.
- The default follows the OS (`prefers-color-scheme`).
- The sun/moon toggle in the top bar overrides the default and is remembered in localStorage under
  `fyp-theme` (`light | dark | system`).
- A tiny inline script in `index.html` applies the theme before React renders, so the page never
  flashes the wrong theme.

## Colour

| Token | Light | Dark | Role |
|---|---|---|---|
| `canvas` | #FAF9FD | #0E0E17 | page background under the grid |
| `surface` | #FFFFFF | #15151F | cards, panels, drawers, tables |
| `surface-2` | #F5F4FA | #1B1B27 | hover rows, inputs, nested panels |
| `surface-3` | #EDECF5 | #232333 | pressed / selected rows, skeletons |
| `line` | #E5E3F0 | #25233A | default 1px border / divider |
| `line-strong` | #D2CFE2 | #34324D | input borders, emphasised dividers |
| `ink` | #1E1D2B | #ECEAF4 | primary text, headings |
| `ink-2` | #55536A | #BEBBD1 | secondary text, labels |
| `ink-3` | #63617B | #A4A1BC | captions, placeholders, metadata (4.5:1 on every surface and on the worst-case card backdrop) |
| `primary` | #4A697B | #7FA3B5 | primary buttons, links, active nav, chart series 1 |
| `primary-hover` | #3C5868 | #93B4C4 | hover on primary |
| `primary-soft` | #E9EFF2 | #1E2A31 | selected nav item, soft primary badges |
| `on-primary` | #FFFFFF | #0E0E17 | text on primary fills |
| `success` | #3F7650 | #7FB08C | improving KPIs, good fit |
| `warning` | #825C21 | #D2AE72 | caution reasons, unstable fit |
| `danger` | #9E5050 | #D58C8C | worsening KPIs, errors, delete |
| `*-soft` | 10–14% tint of each | 18% tint | badge and inline-note backgrounds |

**Rules**

- Violet, `rgb(124 108 196)`, appears only in the background glow and the faint lavender lean of the
  neutrals. It is never used for buttons, links or charts.
- There is one primary colour. A view has at most one filled primary button; other actions are
  secondary (outlined) or quiet (text).
- Every pairing of text and background meets 4.5:1 contrast, or 3:1 for text 18px and larger. In light
  mode `primary` is #4A697B (a darker slate-blue than the #5C7E8F brand swatch, which only reaches 4.3:1 on white);
  in dark mode it is lightened to #7FA3B5. `src/theme/contrast.test.ts` checks every pair against `index.css`.
- The chart category colours (`cat-*`) keep their hues in both themes. Dark mode raises their
  lightness by about 12%, and chart axes and gridlines use `ink-3` and `line`.

## Background (B2 blueprint)

The canvas sits behind the whole app, not behind individual cards. It has three layers, all fixed and
non-scrolling:

1. **Grid:** a 48px grid of 1px lines, with a 12px sub-grid inside it.
   - Light: main lines `#D7D5E8`, sub-grid `#F0EEF8`.
   - Dark: main lines `#28263E`, sub-grid `#171626`.
   - A mask fades the grid out from 45% down the page to the bottom.
2. **Glow:** two ellipses above the top edge.
   - Slate-blue: `rgb(92 126 143 / .28)`, or `.38` in dark mode.
   - Violet: `rgb(124 108 196 / .26)`, or `.34` in dark mode.
3. **Surfaces:** cards are translucent `surface` (alpha .78 light, .62 dark) with a 12px backdrop blur,
   a soft shadow, a 2px category-coloured top edge (`--card-edge`, default `primary`) and, on interactive
   cards, a 2px hover lift. In dark mode they also get a lit inner top edge. Tables, chart plots and
   inputs inside a card sit on a solid `surface` inset (`.solid-inset`). The sidebar and top bar use
   `backdrop-blur-md` over a 75% surface. Menus, dialogs, the command palette and the drawer are
   near-opaque (.94), never see-through: glass is for cards, not for floating layers. Text on cards is
   checked at 4.5:1 against the worst-case backdrop (canvas blended with the violet glow).

## Typography

- The typeface is Inter, with `font-feature-settings: "cv11", "ss01"` (straight-sided digits).
  Numbers use `tabular-nums`.

| Size | Line height | Use |
|---|---|---|
| 12px | 16px | captions, chips, table meta |
| 13px | 20px | secondary text, labels, table body |
| 14px | 22px | default UI text, buttons, inputs |
| 16px | 26px | reading text (chat answers, explanations) |
| 20px | 28px | card titles, section headings, weight 600 |
| 24px | 32px | page titles, weight 600, letter-spacing −0.01em |
| 32px | 38px | KPI hero numbers, weight 600, tabular |
| 40px | 46px | login hero heading only, weight 600, −0.02em |

- Weights in use are 400, 500 and 600.
- Text is always sentence case. No `uppercase` class or tracking-wide anywhere, labels and table headers included.

## Spacing and layout

- Spacing uses a 4px base and the scale 4, 8, 12, 16, 20, 24, 32, 40, 48, 64.
- Inside a card the padding is 20px, or 16px on dense tables. The gap between cards is 16px, and the gap
  between page sections is 32px.
- App shell:
  - The sidebar is 248px wide, or 64px when collapsed.
  - The top bar is 56px high and sticky.
  - Content has a maximum width of 1280px with 32px side padding, or 16px under 768px.
- Every page header has the same layout: a breadcrumb or eyebrow, then the title (24px), then a
  one-line description, with the page's actions aligned right on the same row.

## Shape and depth

- Radius is 6px for chips and badges, 8px for buttons and inputs, 12px for cards and panels, and 16px
  for dialogs and the chat drawer. Avatars and the toggle are full circles.
- Shadows:
  - `shadow-card` is a 1px `line` ring plus `0 1px 2px rgb(30 29 43 / .04)`.
  - `shadow-pop` is used on menus, the command palette, dialogs and the drawer:
    `0 12px 32px rgb(30 29 43 / .14), 0 2px 6px rgb(30 29 43 / .08)`.
  - In dark mode, shadows use black at double the opacity.
- Motion is 120ms for hover/press and 200ms for panels and drawers, with `cubic-bezier(.2,.8,.2,1)`.
  All of it respects `prefers-reduced-motion`.

## Components

- **Buttons:**
  - Primary is a filled `primary` button with `on-primary` text.
  - Secondary is `surface` with a `line-strong` border.
  - Quiet is text only, with a `surface-2` background on hover.
  - Danger is like secondary, but with `danger` text and a `danger` fill on confirm.
  - Every button has a visible 2px `primary` focus ring with a 2px offset.
  - Disabled buttons stay readable (`ink-3` on `surface-2`) and say why in a tooltip.
- **Inputs:** 36px high, `surface-2` fill, `line-strong` border. Focus switches to a `primary` border plus
  the ring. Labels sit above the input (13px `ink-2`) and help text sits below (12px `ink-3`).
- **Cards:** the `.card` class (translucent, blurred) with `shadow-card`, 12px radius and a 2px top edge in
  the card's category colour. The header holds the title (16–20px), an optional subtitle, and actions
  top-right. `.card-lift` adds the hover lift on cards that are links or buttons only.
- **Tables:** 13px text, rows 44px high, `line` dividers, and a `surface-2` background on row hover.
  Header text is 12px `ink-3` in sentence case, and the header sticks when the table scrolls.
- **Badges and chips:** 12px text at weight 500, a `*-soft` background with the matching colour as text,
  and 6px radius. They are never uppercase.
- **Navigation:** sidebar items are 36px high. The active item has a `primary-soft` background, `primary`
  text and a 2px left indicator. The recent-runs list is under a quiet "Recent runs" label.
- **Top bar:** breadcrumb on the left; on the right, the Ctrl+K search trigger, the theme toggle and the
  user menu. The user menu holds Settings and Log out.
- **Command palette (Ctrl+K / ⌘K):** a centred dialog 560px wide with a search input and grouped results.
  - The groups are Navigate, Recent runs, Datasets and Actions (New analysis, Toggle theme, Ask the
    assistant).
  - It is driven entirely by the keyboard: arrow keys, Enter to choose, Esc to close.
- **Chat drawer:** 420px wide on the right, full screen on mobile, 16px radius on the left corners, and
  `shadow-pop`. Assistant text is 16/26 `ink`, citation chips use the badge style, and the Unverified chip
  uses the warning style.
- **Notes and warnings:** shown as one inline line of 13px text with an icon, using the `*-soft` background
  only when the note matters. They never stack.
- **Empty, loading and error states:**
  - An empty state is a 40px icon, a headline, one line of explanation and one action.
  - Loading uses skeletons in `surface-3` that pulse, unless reduced motion is on.
  - Errors say what happened and what to do next.

## Imagery and icons

- Icons come from lucide-react, the existing set: 16px inline and 20px in navigation, with a 1.75
  stroke. Icons never replace words on their own, except the theme toggle and close buttons, which have
  aria-labels.
- There are no stock photos or illustrations. The login page uses the blueprint background plus a small
  product preview card built from real UI parts.

## Avoid

- Purple gradients on buttons or text, see-through menus or dialogs, or more than one filled button per view.
- Stacked banners, uppercase tags, emoji, and generic "AI" sparkle icons.
