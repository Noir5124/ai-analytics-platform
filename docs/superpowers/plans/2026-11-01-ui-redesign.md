# UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give the React frontend a light and dark theme on the "B2" blueprint-grid background, raised category-edged cards, a Ctrl+K command palette, a split login/register, safe markdown in the assistant drawer, and better-placed options on every page.

**Architecture:** Every colour becomes a CSS variable holding RGB channels, exposed to Tailwind as semantic names (`surface`, `ink`, `line`, `primary`, ...) with `darkMode: "class"`. One codemod (Task 1) rewrites the legacy classes (`bg-white`, `border-frost`, `text-primary-900`, `text-muted-700`) to the semantic ones, so no component needs `dark:` overrides and a theme switch only swaps variables. A `ThemeProvider` owns the choice (system / light / dark); an inline script in `index.html` applies it before first paint. Pages share one `PageHeader` (title left, actions right). A plain-React `CommandPalette` is driven by a small command registry.

**Tech Stack:** React 18 + TypeScript + Vite, Tailwind 3.4, Recharts 2.15, TanStack Query 5, React Router 6, lucide-react, Vitest + Testing Library, Playwright (Docker stack). No new runtime dependency. One dev-only dependency in Task 8 (`@axe-core/playwright`, exact version pinned after `npm view`).

**Spec:** this document's "Design decisions" section (there is no separate spec). Also read `D:\FYPP\CLAUDE.md` (UI rules, "Frosted aura", Predictions/What-if UI), `D:\FYPP\DESIGN.md` (untracked draft; Task 1 reconciles and commits it), and the memory notes `ui-redesign-2026-11.md` and `ui-no-ai-look.md`.

## Design decisions

These are the user's binding decisions (2026-11-01). Where `DESIGN.md` disagrees, this section wins and Task 1 edits `DESIGN.md` to match.

1. **Theme.** Light and dark. Follows the OS (`prefers-color-scheme`). A sun/moon toggle in the top bar overrides and is remembered in `localStorage` key `fyp-theme` (`light | dark | system`), every access wrapped in try/catch. `index.html` carries an inline script that sets `class="dark"` (plus `data-theme` and `color-scheme`) on `<html>` before first paint. Tailwind `darkMode: "class"`. Every surface, text, border, chart colour, tooltip, skeleton, toast, modal and drawer works in both themes. Recharts reads its colours from CSS variables, and charts re-render when the theme changes.
2. **Background "B2".** Fixed, static layer behind the app (also behind login/register): a 48px line grid plus a faint 12px sub-grid, masked to fade out towards the bottom (fully visible to ~45% of the page height, transparent at the bottom); a top glow of slate-blue `rgb(92 126 143 / .28)` (dark `.38`) plus violet `rgb(124 108 196 / .26)` (dark `.34`). Light: canvas `#FAF9FD`, grid `#D7D5E8` / `#F0EEF8`. Dark: canvas `#0E0E17`, grid `#28263E` / `#171626`, card base `#15151F`. Violet appears only in the background and the lavender lean of neutrals. Primary actions, nav and charts stay slate-blue `#5C7E8F` (dark `#7FA3B5` so it passes contrast). No animation.
3. **Cards pop.** Semi-transparent surface (`rgb(var(--surface) / var(--card-alpha))`, alpha about .78 light and .62 dark) with `backdrop-blur-md`, a soft shadow, a 2px category-coloured top edge (the existing `cat-*` tokens; default edge is `primary`), and a 2px hover lift on interactive cards only. Dark cards add a lit inner top edge (`inset 0 1px 0 rgb(255 255 255 / .06)`) and a deep shadow. Text on cards must stay at WCAG AA (4.5:1, 3:1 for 18px+) measured against the worst-case backdrop (canvas blended with the violet glow). Tables, chart plot areas and inputs inside a card sit on a solid `surface` inset (class `solid-inset`) so they stay crisp. Menus, dialogs, the palette and the drawer are near-opaque (`.94`), never see-through.
4. **Option placement** (audit below). Primary action top-right of the page header; destructive actions separated; run actions grouped in the results header; theme toggle, palette trigger and account menu in the top bar.
5. **Login/register.** Split layout: a brand panel on the B2 background (product preview card built from real UI parts, no stock art) next to the form; polished in both themes; stacks under 1024px.
6. **Ctrl+K palette** (also Cmd+K), plain React: navigate to pages, recent runs and results tabs; actions: New analysis, Toggle theme, Ask the assistant (current run only), Log out. Keyboard-first, accessible (combobox + listbox pattern). No library: `cmdk` would pull in Radix primitives for a ~200-line component, and we already need custom ranking and the run-aware "Ask the assistant" action.
7. **Chat drawer.** Replies render a SAFE markdown subset (paragraphs, bold, italic, inline code, bullet and numbered lists) from parsed tokens into React elements. Never `dangerouslySetInnerHTML`. Anything else (HTML, links, images, headings, tables) stays literal text. The existing XSS test (`<img src=x onerror=alert(1)>` in `ChatDrawer.test.tsx`) keeps passing.
8. **Existing rules stay.** No emoji, no uppercase caution tags, no stacked banners, sentence case everywhere (this plan also converts the existing uppercase table headers and legends). Inter stays. 8px spacing grid, `rounded-xl` cards.
9. **Screenshots.** Every visual task ends with light and dark screenshots of the pages it touched, saved to `D:\FYPP\.superpowers\ui-<page>-<light|dark>.png`, made with a throwaway account (deleted at the end) and `D:\FYPP\test-data\supply_chain_orders.csv` with niches Supply Chain / Inventory + Sales / Retail. Task 1 builds the screenshot script; later tasks only run it. The user reviews the images.
10. **Quality gates per task:** `docker compose run --rm frontend npx vitest run`, `docker compose run --rm frontend npx tsc --noEmit`, `cd e2e && PW_CHANNEL=chrome npx playwright test` (stack running), and an accessibility check (visible focus ring on every control, accessible names on icon-only buttons, contrast of any new token pair via the Task 1 contrast test).

### Option placement audit

| Page / area | Today | Move | Pattern and source |
|---|---|---|---|
| Top bar (`TopBar.tsx`) | Static title; avatar menu holds only Log out | Breadcrumb left. Right: search trigger "Search or jump to... Ctrl K", theme toggle, account menu (name, email, Settings & privacy, Log out) | Linear: top-bar search trigger and breadcrumb. Vercel dashboard: theme toggle and account menu in the header |
| Sidebar (`Sidebar.tsx`) | "New Analysis" is one nav item among others; Settings and Log out in the footer; "Recent Runs" in title case | "New analysis" becomes the one filled button at the top. Nav: Dashboard, Datasets, Chat. Footer: collapse toggle only (Settings and Log out move to the account menu). Labels in sentence case ("Recent runs") | Linear: "New issue" button at the top of the sidebar. Notion: quiet recent list |
| Page headers (all pages) | Each page lays out its own title; actions at the bottom or scattered | New `PageHeader`: breadcrumb or eyebrow, title, one-line description, actions aligned right on the same row | Stripe Dashboard: consistent page header with primary action top-right |
| Roles review (`RolesReviewPage.tsx`) | Save roles and Continue only after a long table; "Suggest roles" lives inside `RoleSuggestions` | Header actions: Save roles (secondary) and Continue (primary). Sticky bottom bar appears when there are unsaved changes ("3 changes", Discard, Save roles). "Suggest roles" moves to the "Detected roles" section header, right-aligned | Stripe Dashboard: sticky unsaved-changes bar. Notion: section-level actions |
| Analyze (`AnalyzePage.tsx`, `FeatureChecklist.tsx`) | "Select all available" is a ghost button far from the list; Back and Run analysis at the page bottom | Sticky footer bar: "5 analyses selected" left, Back (quiet) and Run analysis (primary) right. "Select all" and "Clear" sit in the checklist header. Back also becomes a breadcrumb link | Vercel: sticky deploy bar. Raycast: selection count next to the primary action |
| New analysis (`NewAnalysisPage.tsx`) | Step text in the header; "Next" bottom-right of a card | Stepper (1 Niches, 2 Upload) in the header; Next stays in the card footer, right; "Change niches" becomes a quiet back link in the card header | Arc: lightweight onboarding stepper |
| Run progress (`RunProgress.tsx`, `RunPage.tsx`) | Progress card only | Add a quiet "Back to datasets" breadcrumb; progress card centred with elapsed state; no new controls | Vercel: deployment progress view |
| Results header (`RunPage.tsx`) | Only "Ask the assistant" top-right | Action group top-right: Run again (secondary, links to `/datasets/:id/analyze`), Export (menu: results JSON, if the API offers it; otherwise omitted), Ask the assistant (primary-outline). Run metadata line: niches, status, finished time | Linear: grouped view actions. Notion: share/actions cluster |
| Results tabs (`ResultsTabs.tsx`) | Plain underline tabs that scroll away | Sticky tab bar under the top bar; tabs scroll horizontally under 768px | Stripe Dashboard: sticky section tabs |
| Datasets (`DatasetsPage.tsx`) | Row actions: "Open" and a red trash icon side by side | "Open" stays as the row's primary link (whole name is a link). Trash moves into a row overflow menu ("Delete dataset..." in danger colour), apart from Open | Linear: row overflow menu for destructive actions |
| Dashboard (`DashboardPage.tsx`) | "View full run" text link | "Open full run" secondary button in the `PageHeader` actions | Stripe Dashboard |
| Settings (`SettingsPage.tsx`) | One "Danger zone" card with two red buttons | Appearance card (theme: System / Light / Dark segmented control) added first; privacy note; danger zone last, visually separated with a divider and outlined (not filled) danger buttons that open the confirm dialog | Vercel: Appearance in settings and a separated danger zone |
| Assistant drawer (`ChatDrawer.tsx`) | Starter chips, plain bubbles | Header with title, subtitle and close; starters as a vertical list; composer pinned bottom with "Enter to send, Shift+Enter for a new line" hint | Notion AI / ChatGPT drawer |

---

## Global Constraints

- Colours only via the Tailwind semantic tokens (`bg-surface`, `text-ink`, `border-line`, ...). No raw hex or `rgb()` in `.tsx` files, no `dark:` variants on individual elements (the one exception is `index.css` and `tailwind.config.ts`).
- Keep these accessible names so the E2E and tests keep working unless a task lists the change: "Register / Create account", "Next", "Continue", "Run analysis", "Ask the assistant", "Log out", "Collapse sidebar", "Expand sidebar", tab names, "Delete <dataset>" buttons (now inside a menu, see Task 6), "Message", "Send", "Close assistant".
- Sentence case for all visible labels (change "New Analysis" to "New analysis", "Recent Runs" to "Recent runs", "Settings & Privacy" to "Settings and privacy" only where Task 3 lists it; update the tests and E2E that read them).
- No emoji, no uppercase text, no stacked banners, no coloured caution tags (CLAUDE.md "Predictive" and "Predictions/What-if UI" rules stay unchanged; Tasks 6 to 7 only restyle those components).
- Radius: `rounded-xl` for cards and panels, `rounded-lg` for buttons and inputs, `rounded-full` for chips and avatars. Spacing on the 4/8px scale.
- Motion: 120ms hover, 200ms panels and drawer, `cubic-bezier(.2,.8,.2,1)`, all under `@media (prefers-reduced-motion: no-preference)`; the background never animates.
- Every `localStorage` access in try/catch.
- Font stays Inter; numbers use `tabular-nums`.
- Each task commits with `git -c user.name="FYP Dev" -c user.email="dylanmarshall5124@gmail.com" commit`; messages end with a blank line, then `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Theme flash and storage failure: `localStorage` throwing (private window), `fyp-theme` holding junk, and the OS theme changing while "system" is chosen. Expected: falls back to system, never throws, no wrong-theme flash (Task 1 tests).
2. Text over see-through cards in the worst case (dark mode under the violet glow, light mode under the slate glow). Expected: AA holds (Task 1 contrast test; Task 2 `Card` test).
3. Charts after a theme switch: a chart mounted in light must show dark-theme colours after the toggle without a reload (Task 2 test), and exported chart images must not come out with light text on a transparent background.
4. Hostile assistant text: HTML, `javascript:` links, unclosed `**`, a 5,000-character line, very long unbroken tokens. Expected: rendered as literal text, no layout overflow (Task 5 tests).
5. Command palette edge cases: opened while a dialog or the drawer is open, typing with the IME, no results, a run list of 0 or 100 items, "Ask the assistant" with no run open. Expected: focus trapped and restored, "No results" message, the action hidden (not disabled) off a run page (Task 3 tests).

---

## File structure

```
frontend/
  index.html                          MODIFY  inline no-flash theme script, theme-color meta
  tailwind.config.ts                  MODIFY  darkMode class, semantic colours from CSS vars, shadows, fonts
  src/index.css                       MODIFY  all variables (light + dark), B2 canvas, card/solid-inset classes
  src/theme/ThemeProvider.tsx         CREATE  theme state, useTheme(), applyTheme()
  src/theme/themeStorage.ts           CREATE  safe read/write of fyp-theme
  src/theme/contrast.test.ts          CREATE  parses index.css, checks token pairs
  src/theme/legacyClasses.test.ts     CREATE  fails if any legacy colour class is still in src
  src/components/layout/Canvas.tsx    CREATE  fixed B2 background element (aria-hidden)
  src/components/layout/ThemeToggle.tsx   CREATE (Task 3)
  src/components/layout/AccountMenu.tsx   CREATE (Task 3)
  src/components/layout/Breadcrumbs.tsx   CREATE (Task 3)
  src/components/palette/CommandPalette.tsx   CREATE (Task 3)
  src/components/palette/PaletteProvider.tsx  CREATE (Task 3) context: open/close, register handlers
  src/lib/commands.ts                 CREATE (Task 3) buildCommands(), rankCommands()
  src/components/ui/PageHeader.tsx    CREATE (Task 2)
  src/components/ui/Menu.tsx          CREATE (Task 2) small accessible dropdown menu (used by account menu, row menus, Export)
  src/components/ui/StickyBar.tsx     CREATE (Task 2) sticky action bar
  src/components/ui/SegmentedControl.tsx  CREATE (Task 2)
  src/lib/markdown.ts                 CREATE (Task 5) parseMarkdown()
  src/components/chat/Markdown.tsx    CREATE (Task 5)
  e2e/tests/ui-shots.spec.ts          CREATE (Task 1) screenshot runner, skipped unless UI_SHOTS is set
```

---

## Task 1: Theme foundation, B2 background, token codemod

**Parallel:** none; it runs first and alone. It touches every component through the codemod.

**Files:**
- Modify: `frontend/tailwind.config.ts`, `frontend/src/index.css`, `frontend/index.html`, `frontend/src/main.tsx`, `D:\FYPP\DESIGN.md`, `D:\FYPP\CLAUDE.md` (UI section: dark mode, tokens, background)
- Create: `frontend/src/theme/ThemeProvider.tsx`, `frontend/src/theme/themeStorage.ts`, `frontend/src/components/layout/Canvas.tsx`, `frontend/scripts/migrate-tokens.mjs` (deleted at the end of the task), `e2e/tests/ui-shots.spec.ts`
- Test: `frontend/src/theme/ThemeProvider.test.tsx`, `frontend/src/theme/contrast.test.ts`, `frontend/src/theme/legacyClasses.test.ts`
- Modify (by codemod only): every `.tsx` under `frontend/src` that uses legacy classes
- Modify: `e2e/playwright.config.ts` (`testIgnore: process.env.UI_SHOTS ? [] : /ui-shots/`; when `UI_SHOTS` is set run only that spec)

**Interfaces:**
- Produces (Tailwind colour names, each `rgb(var(--c-<name>) / <alpha-value>)`): `canvas`, `surface`, `surface-2`, `surface-3`, `line`, `line-strong`, `ink`, `ink-2`, `ink-3`, `primary` (+ `primary-hover`, `primary-soft`, `on-primary`), `success`, `warning`, `danger` (each with `-soft`), `cat-money|operations|quality|people|marketing|other`.
- Produces (CSS vars read by charts, same names as today so `themeVar`, `chartColor`, `accentColor` keep working): `--chart-primary|muted|success|warning|danger|frost|text|ink|on-fill`, `--chart-s1..s6`, `--cat-*`.
- Produces (utility classes in `index.css`): `.card` (translucent surface, blur, shadow, top edge from `--card-edge`), `.card-lift` (hover lift), `.solid-inset` (opaque `surface`), `.focus-ring` (2px `primary` ring with 2px offset). Shadows `shadow-card`, `shadow-pop`.
- Produces (React):
  - `type ThemeChoice = "system" | "light" | "dark"`
  - `ThemeProvider({children})`
  - `useTheme(): { choice: ThemeChoice; resolved: "light" | "dark"; setChoice(c: ThemeChoice): void; toggle(): void }` where `toggle()` stores the opposite of `resolved` as an explicit choice.
  - `readStoredTheme(): ThemeChoice` and `writeStoredTheme(c: ThemeChoice): void` in `themeStorage.ts` (both swallow storage errors; junk values read as `"system"`).
  - `Canvas()`: `<div aria-hidden="true" className="app-canvas" />`, rendered once in `main.tsx` above `<App />`.
- Produces (screenshots): `UI_SHOTS=<comma list> PW_CHANNEL=chrome npx playwright test ui-shots` writes `D:\FYPP\.superpowers\ui-<page>-<light|dark>.png` for each requested page key: `login, register, new, roles, analyze, run-progress, overview, kpis, analytics, predictions, whatif, quality, cleaning, datasets, dashboard, settings, chat, palette`. It registers a throwaway account, uploads `test-data/supply_chain_orders.csv` with Supply Chain / Inventory + Sales / Retail, runs the analysis, captures each page in both themes (it sets `fyp-theme` via `page.addInitScript`), mocks `/api/chat/*` so the chat shot shows a markdown reply, and deletes the account in an `afterAll` through Settings.

- [ ] **Step 1: Write the failing tests**
  - `ThemeProvider.test.tsx`: `readStoredTheme()` returns `"system"` for empty, `"purple"`, and when `localStorage.getItem` throws; `toggle()` from a system-resolved-light page writes `"dark"` and adds `class="dark"` and `data-theme="dark"` to `document.documentElement`; with choice `system`, a `matchMedia` change event flips `resolved`; `writeStoredTheme` does not throw when `setItem` throws.
  - `contrast.test.ts`: parse `:root` and `:root.dark` blocks of `index.css`, convert the RGB channels, and assert ratios: `ink`, `ink-2`, `ink-3` on `surface`, `surface-2` and on the worst-case card backdrop (canvas blended 50/50 with the violet glow colour, then the translucent card alpha applied over it) are at least 4.5; `on-primary` on `primary` at least 4.5; `primary`, `success`, `warning`, `danger` on `surface` at least 4.5 (their text uses), `cat-*` on `surface` at least 3.0 (non-text), in both themes. DESIGN.md's draft `ink-3` (`#8C8AA0`) is about 3.2:1 on white and will fail; darken light `ink-3` until it passes (about `#6F6D86`).
  - `legacyClasses.test.ts`: read every `src/**/*.tsx`, assert none matches `\b(bg-white|border-frost|bg-frost|text-muted|bg-muted|border-muted|text-primary-\d|bg-primary-\d|border-primary-\d|ring-primary-\d)` except in test files.

- [ ] **Step 2: Run to verify failure**
  Run: `docker compose run --rm frontend npx vitest run src/theme`
  Expected: FAIL (modules missing).

- [ ] **Step 3: Define the tokens in `index.css` and `tailwind.config.ts`**
  Use DESIGN.md's table for values (it is the starting palette); channels as space-separated RGB (`--c-surface: 255 255 255`). `:root` holds light, `:root.dark` holds dark, plus `color-scheme`. Add `--card-alpha` (.78 / .62), `--card-edge` (default `rgb(var(--c-primary))`), `--grid-major`, `--grid-minor`, `--glow-slate`, `--glow-violet`. Dark `cat-*` are the same hues about 12% lighter. Re-point the existing `--chart-*` and `--cat-*` vars at the new channels (`--chart-text` = `ink-2`, gridlines `line`). Remove the legacy `primary-50..900`, `muted`, `frost`, `white` scales from the Tailwind config only after Step 5 passes. `.app-canvas` is `position: fixed; inset: 0; z-index: -1; pointer-events: none` with layered backgrounds: two radial glows, then the 48px and 12px line grids as `linear-gradient`s, and `mask-image: linear-gradient(to bottom, #000 45%, transparent 100%)` on the grid layers (use a `::before` for the grids so the glow is not masked).

- [ ] **Step 4: Implement `ThemeProvider`, `themeStorage`, `Canvas`; add the no-flash script to `index.html`**
  The inline script duplicates the 6-line resolve logic (read `fyp-theme` in try/catch, fall back to `matchMedia("(prefers-color-scheme: dark)")`, set class, `data-theme` and `style.colorScheme`). Wrap `main.tsx` in `ThemeProvider` (outermost) and render `<Canvas />`. `AppShell` and `AuthLayout` backgrounds become transparent so the canvas shows.

- [ ] **Step 5: Write and run `scripts/migrate-tokens.mjs`, then review the diff**
  Mapping (apply to class strings in `.tsx`, longest match first): `bg-white` to `bg-surface`; `bg-white/NN` and `hover:bg-white/60` to `bg-surface/NN` and `hover:bg-surface-2`; `border-frost-dark` to `border-line-strong`; `border-frost` to `border-line`; `bg-frost-light` to `bg-surface-2`; `bg-frost` to `bg-surface-3`; `text-primary-900|800` to `text-ink`; `text-primary-700|600` to `text-primary`; `text-muted-700` to `text-ink-2`; `text-muted(-500|-600)?` to `text-ink-3`; `bg-primary-500|bg-primary` stays `bg-primary`; `bg-primary-50|100` to `bg-primary-soft`; `text-white` on `bg-primary`/`bg-success`/`bg-danger` to `text-on-primary`; `ring-primary-\d+` and `focus-visible:ring-primary-\d+` to `ring-primary`; `ring-white` to `ring-surface`; `placeholder:text-muted` to `placeholder:text-ink-3`; `bg-muted-100` (disabled) to `bg-surface-2 text-ink-3`; `uppercase tracking-wide` removed (table headers and legends become sentence case, 12px, `font-medium text-ink-3`). Run it once, delete the script, then read the diff of the 20 largest changed files for wrong semantic picks (links vs headings).
  Run: `docker compose run --rm frontend npx vitest run && docker compose run --rm frontend npx tsc --noEmit`
  Expected: PASS. Tests that read capitalised labels ("Recent Runs", "New Analysis") keep passing here; Task 3 renames them.

- [ ] **Step 6: Reconcile `DESIGN.md` and `CLAUDE.md`**
  In `DESIGN.md`: theme via `class="dark"` (also `data-theme`), cards translucent with blur and a 2px category top edge and hover lift (replace "opaque surface" and "no coloured top border" and "no glass anywhere else"), keep "glass on cards is never used on menus/dialogs", fix `ink-3` to the value that passes, sentence case instead of "never uppercase" wording where it conflicts. Commit `DESIGN.md` (it is untracked today). In `CLAUDE.md` replace the "UI theme" paragraph with the semantic-token and dark-mode rules and add `fyp-theme`.

- [ ] **Step 7: Build `ui-shots.spec.ts` and run it for `login`**
  Run: `cd e2e && UI_SHOTS=login PW_CHANNEL=chrome npx playwright test ui-shots`
  Expected: `ui-login-light.png` and `ui-login-dark.png` in `.superpowers`, the grid visible, no hex in the DOM, no console errors.

- [ ] **Step 8: Full gates, screenshots of `datasets` and `dashboard` in both themes (smoke test of the codemod), commit**
  Run vitest, tsc, E2E (the flow test must still pass).
  Commit message: `feat(ui): light/dark theme tokens, B2 background, token codemod`, then a blank line and the Co-Authored-By line from Global Constraints.

---

## Task 2: UI primitives and chart theming

**Parallel:** can run alongside Tasks 3, 4 and 5 (after Task 1). It owns `components/ui/*`, `components/charts/*` and the three chart files in `components/results/`. It does not touch `layout/`, `chat/`, `palette/`, `pages/AuthLayout|Login|Register`.

**Files:**
- Modify: `frontend/src/components/ui/{Card,Button,Input,Badge,Skeleton,Toast,ConfirmDialog,EmptyState,ErrorBoundary}.tsx`
- Create: `frontend/src/components/ui/{PageHeader,Menu,StickyBar,SegmentedControl}.tsx`
- Modify: `frontend/src/components/charts/{shared,ChartCard,ChartRenderer,BarChart,BoxPlot,DonutChart,Heatmap,HistogramChart,LineAreaChart,LollipopChart,ScatterChart,StackedBarChart,exportChart}.tsx`, `frontend/src/components/results/{ForecastChart,LearningCurveChart,ConfusionMatrix}.tsx`, `frontend/src/components/kpis/Sparkline.tsx`
- Test: `frontend/src/components/ui/ui.test.tsx` (extend or create), `frontend/src/components/charts/theme.test.tsx`

**Interfaces:**
- Consumes (Task 1): semantic Tailwind tokens, `.card`, `.card-lift`, `.solid-inset`, `useTheme()`.
- Produces:
  - `Card({ accent?: "money"|"operations"|"quality"|"people"|"marketing"|"other"|"primary"; lift?: boolean; padding?: "md"|"sm"|"none" } & HTMLAttributes<HTMLDivElement>)`; `accent` sets `--card-edge` inline to `var(--cat-<accent>)` through a style variable (not a raw colour). Default `accent="primary"`, `lift=false`, `padding="md"` (20px).
  - `PageHeader({ title: string; description?: string; eyebrow?: ReactNode; actions?: ReactNode })`: an `<header>` with `<h1>` (24px) left and `actions` right on the same row; wraps under 640px with actions below.
  - `Menu({ label: string; trigger: ReactNode; items: { id: string; label: string; icon?: LucideIcon; tone?: "default"|"danger"; onSelect(): void; separatorBefore?: boolean }[]; align?: "left"|"right" })`: button with `aria-haspopup="menu"` and `aria-expanded`; `role="menu"` / `menuitem`; arrow keys, Home/End, Escape returns focus to the trigger, click outside closes.
  - `StickyBar({ children })`: `position: sticky; bottom: 16px`, solid `surface` at .94, `shadow-pop`, `rounded-xl`, `role="region"` with `aria-label="Actions"`.
  - `SegmentedControl<T extends string>({ label: string; value: T; options: { value: T; label: string; icon?: LucideIcon }[]; onChange(v: T): void })`: `role="radiogroup"`, arrow-key navigation.
  - Chart helpers keep their signatures; `tick()`, `gridStroke()` and `ChartTooltip` read the new vars. Every chart component calls `useTheme()` once so it re-renders on a theme change.

- [ ] **Step 1: Write failing tests**
  - `Card` renders `data-accent="money"` and sets `--card-edge` to `var(--cat-money)`; `lift` adds the `card-lift` class; no `style` contains `#` or `rgb(`.
  - `Menu`: ArrowDown moves between items, Escape closes and refocuses the trigger, a `tone: "danger"` item has the `text-danger` class, selecting an item calls `onSelect` once.
  - `PageHeader` puts `actions` in the same row (`getByRole("banner")`-free: assert the actions container is a sibling of the title container inside one flex wrapper).
  - `theme.test.tsx`: render `ChartCard` with a small `LineAreaChart` spec inside `ThemeProvider`; read the line's `stroke`; call `toggle()`; assert the stroke changed (use `getComputedStyle` stubs that read the `.dark` class) and that no unmount happened.
  - `exportChart`: the exported SVG string contains a `<rect` background filled with the resolved `surface` colour.

- [ ] **Step 2: Run to verify failure** (`npx vitest run src/components/ui src/components/charts`). Expected: FAIL.

- [ ] **Step 3: Implement the primitives**
  Button: variants `primary` (filled, only one per view), `secondary` (surface + `line-strong` border), `quiet` (rename of `ghost`; keep `ghost` as an alias so call sites compile), `danger` (outlined `danger` text; `danger-solid` used only inside `ConfirmDialog` for the confirm button). All have `focus-visible:ring-2 ring-primary ring-offset-2 ring-offset-canvas`. Disabled shows `ink-3` on `surface-2` and accepts a `title` hint. Input: 36px high, `surface-2` fill, `line-strong` border, label above 13px, help text below. Badge: 12px, 6px radius, `*-soft` backgrounds, no uppercase. Skeleton: `bg-surface-3`, `animate-pulse` only under `motion-safe`. Toast and ConfirmDialog: near-opaque surface, `shadow-pop`, backdrop scrim `bg-ink/40`, focus trap kept as today. EmptyState: 40px icon, headline, one line, one action.

- [ ] **Step 4: Chart theming**
  `shared.tsx`: tooltip card `bg-surface border-line shadow-pop`; axis ticks `ink-3`, gridlines `line`; legend `ink-2`. Replace any component-level colour that is not a `--chart-*` / `--cat-*` var. Heatmap and ConfusionMatrix intensity scales must derive from `--chart-primary` with alpha so they read in both themes. Sparkline min/max markers use `surface` as their stroke. `exportChart.tsx`: add the resolved `surface` background rect before serialising.

- [ ] **Step 5: Run tests, tsc, E2E.** Expected: PASS.

- [ ] **Step 6: Screenshots.** `UI_SHOTS=kpis,analytics,predictions,whatif,datasets PW_CHANNEL=chrome npx playwright test ui-shots`. Check that tooltips, axes, donut labels and heatmap cells are legible in dark. Commit.

---

## Task 3: App shell, top bar, sidebar, command palette

**Parallel:** can run alongside Tasks 2, 4 and 5. It owns `components/layout/*`, `components/palette/*`, `lib/commands.ts`, `App.tsx`. It is the only parallel task allowed to edit `e2e/tests/flow.spec.ts` (sidebar and logout hunks, lines ~31-40, ~94, ~104).

**Files:**
- Modify: `frontend/src/components/layout/{AppShell,Sidebar,TopBar}.tsx`, `frontend/src/components/layout/AppShell.test.tsx` (the existing sidebar tests live here), `frontend/src/App.tsx`, `e2e/tests/flow.spec.ts`
- Create: `frontend/src/components/layout/{ThemeToggle,AccountMenu,Breadcrumbs}.tsx`, `frontend/src/components/palette/{CommandPalette,PaletteProvider}.tsx`, `frontend/src/lib/commands.ts`
- Test: `frontend/src/lib/commands.test.ts`, `frontend/src/components/palette/CommandPalette.test.tsx`, `frontend/src/components/layout/TopBar.test.tsx`

**Interfaces:**
- Consumes: `useTheme()` (Task 1), `Menu` (Task 2; if Task 2 has not merged, build against the interface above and swap in), `useRecentRuns()` and `isFinished` from `lib/runs`, `useAuth()`.
- Produces:
  - `interface Command { id: string; group: "Navigate" | "Recent runs" | "Results tabs" | "Actions"; label: string; hint?: string; keywords?: string[]; icon?: LucideIcon; run(): void }`
  - `buildCommands(ctx: { navigate(to: string): void; runs: RunSummary[]; currentRunId: string | null; tabs: { id: string; label: string }[]; toggleTheme(): void; logout(): void; openAssistant: (() => void) | null }): Command[]`. "Ask the assistant" is included only when `openAssistant` is non-null; "Results tabs" only when `currentRunId` is set (each runs `navigate("/runs/<id>?tab=<tab>")`).
  - `rankCommands(commands: Command[], query: string): Command[]`: case-insensitive; exact prefix beats word-start beats substring beats subsequence; stable within a score; empty query keeps group order.
  - `PaletteProvider` and `usePalette(): { open: boolean; setOpen(v: boolean): void; registerAssistant(open: (() => void) | null): void; registerTabs(tabs: {id,label}[] | null): void }`. `RunPage` (Task 7) calls `registerAssistant` and `registerTabs`; until then the actions are simply absent.
  - `ThemeToggle()`: icon button, `aria-label` "Switch to dark theme" / "Switch to light theme" (describes the action), shows sun in dark and moon in light.
  - `AccountMenu()`: uses `Menu`; items "Settings and privacy" (navigates `/settings`) and "Log out" (danger tone is NOT used for log out; `separatorBefore`).
  - `Breadcrumbs`: derives from `useLocation()` ("Datasets / orders.csv / Roles") using a `ROUTE_LABELS` map; the last crumb is `aria-current="page"` and rendered as plain text.

- [ ] **Step 1: Write failing tests**
  - `commands.test.ts`: `rankCommands(cmds, "dat")` puts "Datasets" before "Run: dataset_x"; `"zzz"` returns `[]`; `buildCommands` with `openAssistant: null` has no "Ask the assistant"; with `currentRunId: null` has no tab commands; recent-run commands navigate to `/runs/<id>`.
  - `CommandPalette.test.tsx`: Ctrl+K and Meta+K open it (`role="dialog"`, `aria-modal`, input `role="combobox"` with `aria-expanded`, `aria-controls`, `aria-activedescendant` updating on ArrowDown); Enter runs the active command and closes; Escape closes and returns focus to the previously focused element; Tab stays inside; typing `zzz` shows "No results"; the shortcut is ignored while typing inside another `input` only when `event.key` is not Ctrl/Meta+K (Ctrl+K always opens); opening while the ConfirmDialog is open is allowed and restores focus correctly; IME composition (`isComposing`) does not trigger Enter.
  - `TopBar.test.tsx`: shows the search trigger with text "Search or jump to" and the `Ctrl K` hint (`Cmd K` on Mac via `navigator.platform`), the theme toggle and the account menu; no Log out in the sidebar.
  - Update `AppShell.test.tsx` assertions to the sentence-case labels ("New analysis", "Recent runs") and to Log out living in the account menu.

- [ ] **Step 2: Run to verify failure.** `npx vitest run src/lib/commands src/components/palette src/components/layout`. Expected: FAIL.

- [ ] **Step 3: Implement** `commands.ts` (pure), `PaletteProvider` (global keydown listener, cleaned up on unmount), `CommandPalette` (centred 560px dialog, scrim, near-opaque `surface`, `shadow-pop`, grouped listbox with `role="option"` rows, active row `bg-primary-soft`, footer hint row "Arrow keys to move, Enter to choose, Esc to close", mouse hover sets active row). Restore focus to `document.activeElement` captured at open.

- [ ] **Step 4: Shell changes.** `Sidebar`: "New analysis" becomes the single filled `Button`-styled link at the top (collapsed: icon-only with title); nav items Dashboard, Datasets, Chat; "Recent runs" heading in sentence case; footer only has the collapse toggle; active item `bg-primary-soft text-primary` with a 2px left indicator; width 248px, collapsed 64px. `TopBar`: breadcrumbs left; right side: palette trigger button (opens the palette), `ThemeToggle`, `AccountMenu`. Both stay `backdrop-blur-md` over `surface/75`. `AppShell`: wrap in `PaletteProvider`, render `CommandPalette` once, content `max-w-[1280px]` with 32px (16px under 768px) side padding.

- [ ] **Step 5: Update E2E for moved controls.** In `flow.spec.ts`: "Recent Runs" to "Recent runs" (three places); Log out becomes `page.getByRole("button", { name: /account/i }).click()` then `getByRole("menuitem", { name: "Log out" })` (give the account menu trigger `aria-label="Account menu"`). Add one E2E test: press `Control+K`, type "datasets", press Enter, expect URL `/datasets`.

- [ ] **Step 6: Gates and screenshots.** vitest, tsc, E2E. `UI_SHOTS=dashboard,palette PW_CHANNEL=chrome ...` (the `palette` shot opens it with Ctrl+K and a query typed). Check focus rings visible on the trigger, toggle and menu items. Commit.

---

## Task 4: Login and register split layout

**Parallel:** can run alongside Tasks 2, 3 and 5. Files are disjoint (`pages/AuthLayout.tsx`, `LoginPage.tsx`, `RegisterPage.tsx`, `components/PasswordStrength.tsx`). It must keep labels "Full name", "Email", "Password" and the "Create account" and "Sign in" buttons so the E2E needs no change.

**Files:**
- Modify: `frontend/src/pages/{AuthLayout,LoginPage,RegisterPage}.tsx`, `frontend/src/components/PasswordStrength.tsx`
- Create: `frontend/src/pages/AuthPreview.tsx` (the product preview card built from real UI parts)
- Test: `frontend/src/pages/AuthPages.test.tsx` (extend the existing auth page tests if present)

**Interfaces:**
- Consumes: `Card`, `Button`, `Input`, `Badge` (Task 2 versions or the Task 1 codemod-migrated ones; classes only, no API change), `ThemeToggle` is NOT used here; instead `AuthLayout` renders a small standalone theme toggle by calling `useTheme()` directly (Task 1).
- Produces: `AuthLayout({ title, subtitle, children, footer?: ReactNode })` keeps its props; adds the panel. `AuthPreview()` renders a static mini-dashboard: a score ring, two KPI tiles with sparklines (using `Sparkline`) and a "Data quality 92" badge from hard-coded demo numbers, labelled "Example" in the corner.

- [ ] **Step 1: Write failing tests.** Login page renders heading "Welcome back", the brand panel (`getByTestId("auth-brand")`), the toggle (`getByRole("button", { name: /switch to (dark|light) theme/i })`), and submits as before; the preview card has `aria-hidden="true"` (decorative) and contains the text "Example". The form column is the first in DOM order (focus order starts at the form).
- [ ] **Step 2: Run to verify failure.** Expected: FAIL.
- [ ] **Step 3: Implement.** Two columns at `lg` (brand panel 5/12 left, form 7/12 right, vertically centred, max form width 400px); under 1024px the panel collapses into a compact logo row above the form. Brand panel: logo, 40px heading "Understand your business data" (-0.02em), three one-line benefits (no icons-as-words), the `AuthPreview`, and the footnote "Your files are encrypted and the assistant never sees raw rows." The B2 canvas shows through; the panel itself is a `.card` with the default primary edge. The form card is near-opaque. Error text uses the inline `danger-soft` note (one line, `role="alert"`).
- [ ] **Step 4: Gates.** vitest, tsc, E2E (register step must pass untouched).
- [ ] **Step 5: Screenshots.** `UI_SHOTS=login,register ...` light and dark, plus one at 390px width (`login-mobile`). Check contrast of the placeholder and the muted footnote. Commit.

---

## Task 5: Assistant drawer, safe markdown and restyle

**Parallel:** can run alongside Tasks 2, 3 and 4. Owns `components/chat/*` and the new `lib/markdown.ts`.

**Files:**
- Create: `frontend/src/lib/markdown.ts`, `frontend/src/components/chat/Markdown.tsx`
- Modify: `frontend/src/components/chat/{ChatDrawer,MessageBubble,Composer,SetupNotice}.tsx`
- Test: `frontend/src/lib/markdown.test.ts`, `frontend/src/components/chat/Markdown.test.tsx`, `frontend/src/components/chat/ChatDrawer.test.tsx` (extend; keep the existing `<img src=x onerror=alert(1)>` test unchanged)

**Interfaces:**
- Produces:
  - `type Inline = { t: "text"; v: string } | { t: "strong"; c: Inline[] } | { t: "em"; c: Inline[] } | { t: "code"; v: string }`
  - `type Block = { t: "p"; c: Inline[] } | { t: "ul"; items: Inline[][] } | { t: "ol"; start: number; items: Inline[][] }`
  - `parseMarkdown(src: string): Block[]` and `parseInline(src: string): Inline[]` (pure, no DOM).
  - `Markdown({ text }: { text: string })` builds `<p>`, `<ul>`, `<ol>`, `<li>`, `<strong>`, `<em>`, `<code>` elements from the tokens only.
- Rules the parser must follow: blank line separates paragraphs; a single newline inside a paragraph is kept as a soft break (`<br />`); lines starting `* `, `- ` or `+ ` form a bullet list, lines starting `\d+. ` an ordered list (start taken from the first number); `**x**` / `__x__` strong, `*x*` / `_x_` em, `` `x` `` code (no nesting inside code; strong may contain em); an unclosed marker stays literal; `#` headings render as a strong paragraph with the hashes stripped; links, images, HTML, tables, blockquotes and nested lists stay literal text; `snake_case_words` and `2 * 3 * 4` are not treated as emphasis (a marker must touch non-space on its inner side and not sit inside a word for `_`).

- [ ] **Step 1: Write failing tests** (`markdown.test.ts`, all as exact token assertions):
  - `parseInline("**Revenue** rose `12.5%`")` gives strong("Revenue"), text(" rose "), code("12.5%").
  - `parseMarkdown("* a\n* b")` gives one `ul` with 2 items; `"1. a\n2. b"` gives an `ol` with `start: 1`; `"3. x"` gives `start: 3`.
  - `"para one\n\npara two"` gives 2 `p`; `"line1\nline2"` gives 1 `p` with a soft break.
  - Hostile: `"<script>alert(1)</script>"` and `"[x](javascript:alert(1))"` give only `text` tokens containing the raw string; `"**unclosed"` stays literal; `"snake_case_name"` and `"2 * 3 * 4"` stay literal; a 5,000-character single line parses in under 50 ms (no regex backtracking; write the parser as a single linear scan).
  - `Markdown.test.tsx`: rendered output of the hostile inputs contains no `script`, `a`, or `img` element (`container.querySelector`), and `**bold**` yields a `<strong>`.
  - `ChatDrawer.test.tsx`: an assistant reply `"**Revenue** rose:\n* up 12%\n* `EMEA` led"` shows a `strong`, two `listitem`s and a `code`; citation chips and the "Unverified" chip still render under it.
- [ ] **Step 2: Run to verify failure** (`npx vitest run src/lib/markdown src/components/chat`). Expected: FAIL.
- [ ] **Step 3: Implement** the parser and `Markdown`. In `MessageBubble`, assistant text uses `<Markdown>` in a `text-[16px] leading-[26px] text-ink` container with `break-words` and `[overflow-wrap:anywhere]`; user text stays plain `whitespace-pre-wrap`.
- [ ] **Step 4: Restyle the drawer.** Drawer: right side, 420px, `rounded-l-2xl`, near-opaque `surface`, `shadow-pop`, 200ms slide-in under `motion-safe`, scrim only under `md`. Header: title, subtitle, close button with `aria-label="Close assistant"`. Starters as a vertical list of quiet buttons. User bubble `bg-primary-soft`; assistant has no bubble. Citation chips use the Badge style with `primary-soft`; "Unverified" uses the `warning-soft` badge, one chip (unchanged behaviour). Composer pinned at the bottom with the hint "Enter to send, Shift+Enter for a new line". Add focus trap (Tab cycles inside) and restore focus to the opener on close; keep Escape. `SetupNotice` is a normal paragraph with an icon (no banner styling).
- [ ] **Step 5: Gates.** vitest, tsc, E2E (the "assistant isn't set up yet" assertion must still pass).
- [ ] **Step 6: Screenshots.** `UI_SHOTS=chat ...` both themes: a markdown reply with bold, a bullet list and inline code; plus the not-configured state. Commit.

---

## Task 6: Flow pages and option placement (new analysis, roles, analyze, datasets, dashboard, settings)

**Parallel:** after Tasks 1 and 2. Can run in two halves at once: **6a** (`NewAnalysisPage`, `RolesReviewPage`, `AnalyzePage` and their components) and **6b** (`DatasetsPage`, `DashboardPage`, `SettingsPage`). Different files. E2E hunks for 6a are lines ~17-58 of `flow.spec.ts`, for 6b lines ~98-104 and ~165-170.

**Files (6a):**
- Modify: `frontend/src/pages/{NewAnalysisPage,RolesReviewPage,AnalyzePage}.tsx`, `frontend/src/components/{NicheCards,FileDropzone,RoleTable,RoleSuggestions,DataPreviewTable}.tsx`, `frontend/src/components/runs/{FeatureChecklist,TargetPicker,ForecastOptions,RunProgress}.tsx`
- Test: existing component tests for these files, plus `frontend/src/pages/RolesReviewPage.test.tsx`, `frontend/src/components/runs/FeatureChecklist.test.tsx` (create or extend)

**Files (6b):**
- Modify: `frontend/src/pages/{DatasetsPage,DashboardPage,SettingsPage}.tsx`
- Test: `frontend/src/pages/DatasetsPage.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx` (create or extend)

**Interfaces:**
- Consumes: `PageHeader`, `Menu`, `StickyBar`, `SegmentedControl`, `Card({accent})` (Task 2), `useTheme()` (Task 1).
- Produces: no new exports other than a small `RoleChangeBar` component inside `RolesReviewPage.tsx` (private).

- [ ] **Step 1 (6a): Write failing tests.**
  - Roles page: with no overrides there is no sticky bar; after a role change, `getByRole("region", { name: "Actions" })` shows "1 change", a "Discard" button and "Save roles"; "Discard" clears the overrides; the header contains "Continue" (primary) and "Save roles" is disabled until dirty. "Suggest roles" renders in the "Detected roles" section header.
  - Analyze page: the sticky bar reads "N analyses selected" (N excludes the locked cleaning step) and contains "Run analysis"; "Run analysis" stays disabled with the existing `missingOption` hint in its `title`; the checklist header has "Select all" and "Clear" (replace "Select all available"; keep the accessible name "Select all available" on the Select all button so the E2E and tests keep working).
  - New analysis: the stepper exposes `aria-current="step"` on the active step.
- [ ] **Step 2 (6b): Write failing tests.**
  - Datasets: each row has a link "Open <name>" and a menu button `aria-label="More actions for <name>"`; the menu item "Delete dataset..." opens the confirm dialog; there is no standalone trash button in the row.
  - Settings: the Appearance `SegmentedControl` (`role="radiogroup"` named "Theme") sets the theme choice and persists it; the danger zone comes after the privacy card and uses outlined danger buttons.
- [ ] **Step 3: Run to verify failure.** Expected: FAIL.
- [ ] **Step 4: Implement 6a.** Apply the audit table rows for New analysis, Roles review and Analyze. Every page opens with `PageHeader`. `FeatureChecklist` cards: selected card gets a `primary` edge, unavailable cards stay readable at AA with the reason as plain text (no warning colour fill); group legends sentence case. `RoleTable`: sticky header, 44px rows, `surface-2` hover, selects use the Input styling; `DataPreviewTable` inside a `solid-inset`. `RunProgress`: stage list unchanged semantically, `success`/`danger` dots use the soft tokens; progress bar track `surface-3`.
- [ ] **Step 5: Implement 6b.** Datasets: `PageHeader` with "New analysis" (primary) on the right; table in `solid-inset` inside a `Card`; row overflow `Menu`. Dashboard: "Open full run" secondary button in `PageHeader` actions (keep the text "View full run" as the accessible name if any E2E uses it; grep first). Settings: Appearance card, privacy card, then a divider and the danger zone; the dialogs are unchanged.
- [ ] **Step 6: Update E2E.** Delete flow: `page.getByRole("button", { name: /^More actions for delivery_logistics/ }).click()` then `getByRole("menuitem", { name: /Delete dataset/ })` before the existing dialog confirmation (two places: lines ~100 and ~166). Everything else keeps its selectors.
- [ ] **Step 7: Gates and screenshots.** `UI_SHOTS=new,roles,analyze,run-progress,datasets,dashboard,settings ...`, both themes. Commit 6a and 6b separately.

---

## Task 7: Results page (header actions, tabs, overview, KPIs, predictions, what-if)

**Parallel:** after Tasks 1, 2 and 3. Two halves can run at once: **7a** (run header, tabs, quality and cleaning views) and **7b** (KPI, analytics, prediction and what-if views). Disjoint files. 7a owns the `flow.spec.ts` hunks around lines ~60-100.

**Files (7a):**
- Modify: `frontend/src/pages/RunPage.tsx`, `frontend/src/components/results/{ResultsTabs,Overview,OverviewTiles,ScoreCard,QualityDimensions,QualityIssuesTable,CleaningReport,CleaningSummary,TopIssues,KpiStrip,StageWarnings}.tsx`
- Test: `frontend/src/pages/RunPage.test.tsx`, `frontend/src/components/results/ResultsTabs.test.tsx` (extend)

**Files (7b):**
- Modify: `frontend/src/components/kpis/{KpiCard,KpiGrid}.tsx`, `frontend/src/components/results/{KpisTab,AnalyticsTab,PredictionsTab,AnswerCard,HowWeKnow,ModelLeaderboard,DriverSentences}.tsx`, `frontend/src/components/whatif/{WhatIfTab,OutcomePanel,DriverControl,GuidedQuestions,SuggestionCards,ScenarioList,ScenarioCompare}.tsx`
- Test: existing tests for these components (keep green), plus `frontend/src/components/kpis/KpiCard.test.tsx` (extend)

**Interfaces:**
- Consumes: `PageHeader`, `Menu`, `Card({accent, lift})` (Task 2), `usePalette().registerAssistant/registerTabs` (Task 3), `KPI_CATEGORY` accent map already in `KpiCard.tsx`.
- Produces: `ResultsTabs` accepts a new optional `onTabsChange?(tabs: {id: string; label: string}[]): void` so `RunPage` can pass the visible tab list to `registerTabs`.

- [ ] **Step 1 (7a): Write failing tests.**
  - `RunPage` (finished run): the header actions group contains, in order, "Run again" (link to `/datasets/<id>/analyze`), and "Ask the assistant"; a metadata line shows niches and status; clicking "Ask the assistant" opens the drawer; on unmount `registerAssistant(null)` is called.
  - `ResultsTabs`: the tab bar has the sticky class (`sticky`), keeps `role="tablist"`, arrow-key navigation still works, and `onTabsChange` receives only the visible tabs.
  - `ScoreCard` and `OverviewTiles` carry a category/`primary` accent via `Card`.
- [ ] **Step 2 (7b): Write failing tests.**
  - `KpiCard` shows its category colour through `Card accent` (assert `data-accent` equals the KPI category) and has `lift` only when it is a link or button; delta colours still follow "improving green, worsening red" with the dark-mode `success`/`danger` tokens.
  - `OutcomePanel` stays sticky at `lg:top-[4.5rem]` and keeps its single muted note line (regression test for the CLAUDE.md rule; no `uppercase` class anywhere in `whatif/` or `results/`: add a repo-wide grep test `noUppercase.test.ts` in `src/theme/` that fails on `\buppercase\b` in non-test `.tsx` files).
  - `AnswerCard` reliability dots remain and the "Yes, with caution" headline is not wrapped in any badge or banner element.
- [ ] **Step 3: Run to verify failure.** Expected: FAIL.
- [ ] **Step 4: Implement 7a.** `RunPage` header via `PageHeader`: breadcrumb "Datasets / <name>", title `run.dataset_name`, description with niches and relative finish time, actions "Run again" (secondary) and "Ask the assistant" (primary-outline: `border-primary text-primary`, the only emphasised button in the header). Do not add an Export action unless an API endpoint for it already exists in `lib/runs.ts` (it does not today; leave it out and note it in the commit message). Partial-run notice keeps its single `role="alert"` line using `warning-soft`. Sticky tab bar (`sticky top-14 z-10 bg-canvas/80 backdrop-blur`), horizontally scrollable under 768px. Overview cards use `accent` per tile (quality = `quality`, KPIs = `money`, cleaning = `operations`).
- [ ] **Step 5: Implement 7b.** Restyle only; do not change any computed text, `answer.ts`, `predictions.ts`, `whatif.ts` or number formatting. KPI hero row of 3, category edge via `Card accent`, trend area uses `--chart-*`. Model table in a `solid-inset`, "In use" badge in `primary-soft`. What-if outcome panel `.card` with the lit dark edge; sliders: track `surface-3`, filled part `primary`, thumb `primary` with a visible focus ring. "How we know this" stays collapsed by default with charts mounted only when open (existing behaviour; keep its tests).
- [ ] **Step 6: Update E2E.** Only if a name changed; `Ask the assistant` keeps its name. Check the tab and `region` selectors still match.
- [ ] **Step 7: Gates and screenshots.** `UI_SHOTS=overview,kpis,analytics,predictions,whatif,quality,cleaning ...` both themes, plus `chat` open on a run. Commit 7a and 7b separately.

---

## Task 8: Accessibility sweep, screenshot matrix, docs, final review

**Parallel:** none; runs last, after Tasks 1 to 7 are merged on `ui-redesign`.

**Files:**
- Create: `e2e/tests/a11y.spec.ts`
- Modify: `e2e/package.json` (dev dependency `@axe-core/playwright`, exact version chosen with `npm view @axe-core/playwright version` at install time and pinned without `^`), `D:\FYPP\CLAUDE.md` (Status and UI sections), `D:\FYPP\DESIGN.md` (final values), memory is updated by the caller, not here
- Test: `e2e/tests/a11y.spec.ts`

**Interfaces:** consumes everything above. Produces nothing new.

- [ ] **Step 1: Write `a11y.spec.ts`.** For each of login, register, new analysis, roles, analyze, a finished run (Overview, KPIs, Predictions, What-if), datasets, dashboard, settings, the open drawer and the open palette, in light and dark: run `new AxeBuilder({ page }).withTags(["wcag2a","wcag2aa"]).analyze()` and expect zero violations; then press Tab up to 40 times and assert the focused element has a non-`none` outline or box-shadow (visible focus ring).
- [ ] **Step 2: Run it.** `cd e2e && PW_CHANNEL=chrome npx playwright test a11y`. Expected: FAIL on the first run; fix each violation in the owning component (colour tokens go through Task 1's tokens and the contrast test, never a one-off colour), and re-run until PASS. A violation that comes from a third-party Recharts internal may be excluded by selector with a comment explaining why.
- [ ] **Step 3: Full screenshot matrix.** `UI_SHOTS=login,register,new,roles,analyze,run-progress,overview,kpis,analytics,predictions,whatif,quality,cleaning,datasets,dashboard,settings,chat,palette PW_CHANNEL=chrome npx playwright test ui-shots` for light and dark, and `login,overview` at 390px. Confirm the throwaway account is deleted (the spec's `afterAll` goes through Settings; check the run log). Files land in `D:\FYPP\.superpowers\ui-*.png` for the user's review.
- [ ] **Step 4: Remaining checks.** Run the whole gate set: `docker compose run --rm frontend npx vitest run`, `npx tsc --noEmit`, `docker compose run --rm frontend npm run build` (catches Tailwind config errors), and the full E2E. Check `prefers-reduced-motion` by emulating it once and confirming no transform animation runs. Check dark mode with a slow-3G reload that the no-flash script prevents a light flash (the spec screenshots the first paint with `page.route` delaying `/src/main.tsx`).
- [ ] **Step 5: Docs and commit.** Update the CLAUDE.md "Status" paragraph (UI redesign done on `ui-redesign`, awaiting user review of screenshots; merge needs user approval) and finalise DESIGN.md. Commit.
- [ ] **Step 6: Whole-branch review.** One opus reviewer over `git diff master...ui-redesign` against this plan's Design decisions and Review Focus; fix findings; do not merge (merging to master needs user approval after the screenshot review).

---

## Parallelism summary

```
Task 1  (foundation + codemod)                 -- alone, first
   |
   +-- Task 2 (ui primitives + charts)  \
   +-- Task 3 (shell + palette)          } parallel batch B (disjoint files; only Task 3 edits flow.spec.ts)
   +-- Task 4 (login/register)           }
   +-- Task 5 (assistant drawer)        /
   |
   +-- Task 6a (new, roles, analyze)    \  parallel batch C, after Task 2 (and Task 3 for 7)
   +-- Task 6b (datasets, dashboard, settings)
   +-- Task 7a (run header, tabs, quality)
   +-- Task 7b (kpis, predictions, what-if)
   |
Task 8 (a11y, matrix, docs, review)            -- alone, last
```

Batch C tasks edit different hunks of `e2e/tests/flow.spec.ts`; run them in separate worktrees and rebase, or run them one after another if hunks collide.

## Self-review notes

- Spec coverage: theme (1), B2 (1), cards (1 tokens, 2 `Card`, 6 to 7 usage), option placement (audit table; 3, 6, 7), login (4), palette (3), chat markdown (5), existing rules (Global Constraints, `noUppercase` test in 7), screenshots (script in 1, run in every task, matrix in 8), gates (every task).
- Names used across tasks match their Interfaces blocks: `useTheme`, `Card({accent, lift})`, `PageHeader`, `Menu`, `StickyBar`, `SegmentedControl`, `usePalette().registerAssistant/registerTabs`, `parseMarkdown`.
- Known deviation from `DESIGN.md`: it asks for opaque cards, no coloured top border, and "no glass"; the user's later decisions (translucent, blur, category edge, lift) win, and Task 1 Step 6 rewrites those lines.
