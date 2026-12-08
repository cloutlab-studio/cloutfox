# Design

Brutal 2.0: the Brutal universe of cloutlab.studio, tuned for a tool people use all day. Tokens live in `frontend/src/styles/tokens.css` (`--t-*` are the site's own values; the rest are the app's states). Never add a hex value outside that file.

## Look

- Paper `--t-bg` `#F5F0E1` with a faint dot grid, white sheets, black ink `#0A0A0A`; the rail is black. The night palette is in the Dark section.
- Square corners everywhere. Rules are black in light and bone in dark: 3px around sheets, dialogs and under table headers, 2px on fields and buttons, 1px between rows.
- Raised blocks cast a hard offset shadow with no blur (`--t-hard`, `6px 6px 0`). Dialogs `10px`; a danger dialog's shadow is red, an alert's is pink.
- Yellow `--t-accent` only on things you can press and on the active filter, page or segment; pink `--t-accent-2` on hover. Text on yellow is black.
- Blue `--live` is the live state: running rows (left bar, tint), the live stamp, the running counter, focus rings, Stop's hover.
- Red `--error` only for failures and destructive actions.
- Type: Inter Tight Black, uppercase, tracking `-0.04em` for page and dialog titles (`.display`); Inter Tight for UI text; IBM Plex Mono for data cells, labels, buttons and the log. Both ship in `src/assets/fonts/` with their OFL licences and cover Cyrillic.
- User data keeps its case: never put profile names, tags or reasons in an uppercase style (titles carry a generic word, the name goes in the subtitle).
- Status reads by form as well as colour: live is a rotated double-rule stamp, starting a dashed rule, failed a struck red rule.
- Every data cell in a profile row keeps two lines. A narrow window drops the geo column first (container query on the sheet).

## Dark

`data-theme="dark"` on `<html>` turns the same universe into the night shift: neutral graphite paper with a trace of warmth, so the content carries the colour. Page `#0F0F0E`, surfaces `#171716`, raised bands `#1F1E1C`, bone ink `#F2EDE3`. The rail stays ink black. Yellow, pink and blue live keep their jobs; `--live`, `--success`, `--error` and `--warning` become bright inks for the dark surfaces. Red stays red: the danger header and button use `--error` with `--on-error`, not a pink tint.

Rules come in two tiers. `--t-line` draws the page's structure (sheets, table and section rules, fields); `--t-key` draws the edges and offsets of things you press (buttons, launch buttons, checkboxes, switches, segmented controls, source tiles, search engine buttons) and the borders of sheets lifted above the page (dialogs, the drawer, the palette, menus, toasts, the lock and help cards). By day both are ink `#0A0A0A`, so the light theme looks the same as before. By night structure drops to a dim rule `#6F6A61` (3:1 on the surfaces, enough for fields) and only keys and lifted sheets keep the bright bone `#ECE5D3`: what you can press is what is lit. A new pressable takes `--t-key`, a new piece of structure `--t-line`.

Every fill has its own ink: `--t-on-accent` on yellow and pink, `--on-live`, `--on-error`, `--on-success` on state fills. Elevation shadows (`--t-hard*`) go black so big sheets and dialogs do not glow. Interior 1px row rules use `--row-line` and recede. The live ticker uses `--ticker-live` and `--ticker-live-ink`: yellow with ink by day, ink black with bone type by night, where a yellow band across the top would outshine every key. Panels that must stay dark in both themes (the bulk bar, the endpoint chip, the warning mark, the lock stamp, the log) use the rail tokens instead of `--t-fg`.

Settings lives in the bottom left of the rail as a wide button with the theme button next to it; the sound and command buttons sit in one row above. The theme control is also the first field in Settings → Interface. A manual switch wipes the new look in from the control with the View Transition API (0.45s); reduced motion, a background window or an older engine switch at once. The OS scheme reaches the page through `boot.system_theme` and `prefers-color-scheme`; a system change applies without the wipe. `ui/window.py` paints the window background from the same value, so the first frame does not flash the other theme.

## Search page

`src/ui/start/` is the page a profile opens in new tabs (and on launch when it has no start pages or saved tabs). It lives in the same universe: the black rail with the fox and the wordmark, paper or graphite, the dot grid, one sheet with a 3px rule and a hard shadow, a yellow default engine button and a second button in the surface colour. The heading is Inter Tight Black uppercase, the profile line, engine buttons and hint are IBM Plex Mono, and the profile name keeps its case.

The page links the panel's own `:root` and `:root[data-theme=dark]` blocks, read from the built panel CSS, and its own stylesheet uses only `var(--t-*)` values. Adding a hex value to `start.css` is the same mistake as adding one outside `tokens.css`. It follows Settings for the theme, the motion and the language, and its default engine is DuckDuckGo unless Settings says Google.

## Motion

- Easing is the site's spring `--t-ease` (`cubic-bezier(.34,1.56,.64,1)`), `--t-dur` 0.38s; `--t-ease-out` for things that only fade in.
- Buttons lift on hover (shadow grows) and press flat into their shadow on click.
- Rows cascade in on load and on a new filter or search (only the first ~18 wait). Page titles drop in letter by letter. The live stamp lands with a spring; a failure shakes once.
- `data-motion="reduced"` on `<html>` (system setting or Settings → Interface) cuts every animation and transition to nothing. The studio cursor keeps its dot and drops the lagging ring.
- Looping animations change only `transform` or `opacity` and read `--loops` (paused while the window is in the background). A loop on any other property (`outline-offset`, `background-position`, colours) redraws the page every frame: it costs CPU, and in Qt WebEngine each frame's garbage stays in Blink's heap until `lib/gc.ts` collects it. To move a pattern, put it on a pseudo-element one period wider and translate it by a period.

## Sound

- Synthesised in `frontend/src/lib/sound.ts` (Web Audio): no sound files.
- Voices: `tap`, `toggle`, `open`/`close` (sheets), `launch`, `live` (stamp thud), `stop`, `error`, `done` (warm-up, backup, export), `help`.
- Each voice has a minimum gap (`GAPS`), so a bulk launch is one sound. Sound follows Settings (on by default, volume); `help` always plays.

## Cursor

The studio cursor: a square dot and a lagging square ring with a hard shadow that turns yellow over anything pressable (`[data-press]`, buttons, labels). Off by default; only with a mouse, and while Settings keep it on. Text fields keep the text caret.
