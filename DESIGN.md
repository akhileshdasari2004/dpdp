# GDPR Shield interface design

Applies to `frontend/`: the operator console, the landing page and the restricted demonstration. No external asset.

## Stack (2026-12-29)

Next.js replaces the earlier choice of plain HTML, CSS and JavaScript with no build step. Next.js 16 and React 19, pages router, static export, webpack builder (the default Turbopack builder writes an inline script that `script-src 'self'` blocks). `npm run build` publishes to `gds/static/`, which is committed. No Tailwind or component library: the design system is the same `style.css`.

- Console: React components. Screens stay on hash routes, so links are unchanged.
- Landing: rendered by Next.js at build time with no JavaScript. Demonstration: a React page. It must not import from `components/console`, because demonstration mode serves exactly the scripts `demo.html` names (`gds/demo.py`).

## Direction

"The boundary" (v7). A cinematic marketing page and a precise, quiet operator console.

- One motif: a single vertical line that data crosses. The left side holds readable values, the right side holds placeholders, blocked content stops at the line. It is the landing hero, the Playground layout and the architecture diagram.
- Landing: dark stage, large medium-weight headline with one muted phrase, monospace product values at the line. The animation is CSS only (the page keeps `script-src 'none'`), plays once, stops within five seconds, is labelled as an illustration, and is off under `prefers-reduced-motion`. There is no pause control, so nothing may loop.
- Console: neutral surfaces, hairlines, one accent. Dark theme surfaces match the landing stage. Motion only on state changes (result arriving, linked placeholders).

## Colour (2026-12-29)

Black ground, one green accent, orange only for values that are still exposed (and warnings). Gradients are limited to the hero glow, headline phrase, primary buttons, the workbench edge running from orange to green. This replaces the indigo accent and the earlier no-gradient rule. The hexadecimal columns behind the hero are decoration; the product replaces values with placeholders and does not encrypt them, and no text says it does. The landing page is always dark; the console and demonstration open dark, with Light and System still available in the console.

## Tokens

Defined at the top of `frontend/public/style.css`, light and dark. The stored theme choice wins over the system setting.

| Group | Tokens |
|---|---|
| Surfaces | `--canvas`, `--surface`, `--surface-2`, `--surface-hover` |
| Lines | `--line`, `--line-strong`, `--control-line` (inputs) |
| Text | `--text`, `--text-muted`, `--text-subtle` |
| Accent | `--accent`, `--accent-hover`, `--accent-ink`, `--accent-soft`, `--accent-line`, `--focus` |
| States | `--ok*`, `--warn*`, `--danger*`, `--mark-mask`, `--mark-block`, `--mark-allow` |
| Type | `--sans` (Inter or Geist if installed locally, else the system face), `--mono` for code, IDs and JSON; sizes `--fs-xs` to `--fs-l` |
| Space | `--s1` 4px to `--s8` 80px |
| Shape | `--r-s` 4px, `--r-m` 6px (controls), `--r-l` 10px (panels) |
| Layout | `--sidebar-w`, `--content-max`; breakpoints 640, 1024 and 1280px |
| Motion | `--fast` 120ms, `--base` 180ms; all off under `prefers-reduced-motion` |

No font file is bundled or requested.

The mark is two vertical bars with a small bridge. It is inline SVG and uses `currentColor`. Icons are inline 16px line drawings with one stroke width.

## Components

Shell (grouped sidebar that collapses, drawer below 1024px with the page behind it inert, breadcrumb, gateway status, theme control, command palette on Cmd or Ctrl+K), buttons (primary, default, ghost, quiet), inputs, select, search, segmented control, tabs, badges, notices, empty states, tables with horizontal scroll, key and value lists, measure bars, the request chart, crossing, placeholder chip, pipeline, code block with copy control and highlighting, documentation layout with contents list.

Not built, because no screen needs them: pagination, toasts, tooltips beyond the native `title`, confirmation dialogs. Discarding a policy edit offers Undo.

## Rules

- Every number on screen comes from an API response or a stored results document.
- A screen with no data says so. The Overview chart buckets the loaded audit rows by their recorded time; nothing is filled in.
- Server text is rendered as React text. Never `innerHTML` or `dangerouslySetInnerHTML`; the landing page's two build-time insertions of repository files are the only exception.
- The admin key stays in `sessionStorage`. No key is ever rendered.
- An undetected value is never described as absent from the text.
- Unavailable features are labelled unavailable.
- Copy uses no em dashes, middle-dot separators or eyebrow labels.
- The public pages keep their CSP: the landing page runs no script, the demo allows no inline style.
- The product preview on the landing page is a transcription of a real demonstration run. Update it if detection behaviour changes.

## Motion exception

The narrow-screen navigation drawer slides in over 180ms, because a slide helps a modal drawer. Reduced motion turns it off.

## v7 components

- Playground workbench: sample bar, editor with Edit and Marked views, boundary, provider pane, explanation line, request stages. A marked value, its placeholder and its table row highlight together on hover or focus.
- Policy rules form: edits one action or threshold token in the YAML text, so comments and fields it does not know stay as written. It is offered only when its reading of the saved YAML equals the gateway's parsed policy. Weaker changes are named as weaker.
- Inspector: 25 rows per page over the loaded rows only; the count line states the gateway's limit.
- `gds/static/architecture.svg`: request path, trust boundaries, metadata-only audit.
