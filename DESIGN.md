# GDPR Shield interface design

Applies to `gds/static/`: the operator console, the landing page and the restricted demonstration. Plain HTML, CSS and JavaScript. No build step, no new dependency, no external asset.

## Direction

A developer tool for one question: what leaves the application, and what the provider receives. The one memorable element is the **crossing**, two panes with the gateway between them. It appears in the Playground, the demonstration and the landing page. Everything around it stays quiet.

Graphite and off-white surfaces, one indigo accent, green, amber and red only for states. Thin borders, very light shadow. No gradients, glass, glow, hero art, customer logos or compliance badges.

The indigo accent follows the productization brief, which replaces the emerald or teal direction in the development project's notes.

## Tokens

Defined at the top of `style.css`, light and dark. The stored theme choice wins over the system setting.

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
- Server text is written with `textContent`. Never `innerHTML`.
- The admin key stays in `sessionStorage`. No key is ever rendered.
- An undetected value is never described as absent from the text.
- Unavailable features are labelled unavailable.
- Copy uses no em dashes, middle-dot separators or eyebrow labels.
- The public pages keep their CSP: the landing page runs no script, the demo allows no inline style.
- The product preview on the landing page is a transcription of a real demonstration run. Update it if detection behaviour changes.

## Skills

| Source (commit reviewed) | Decision |
|---|---|
| `anthropics/skills` `frontend-design` (719bc4d) | Installed at project level, applied: direction, the single signature element, copy, restraint. |
| `LeoStehlik/no-slop-ui` 0.8.3 (2f72bec) | Already installed, applied. Its shadcn, Sonner and coss recipe stays rejected. |
| `emilkowalski/skills` `emil-design-eng` (3ee2f06) | Installed, applied: press feedback, short property-specific transitions, no motion on keyboard actions. |
| `vercel-labs/agent-skills` `web-design-guidelines` (18e8440) | Installed with its bundled rules, applied as a review list. |
| `addyosmani/web-quality-skills` `accessibility` (afa8da9) | Installed, applied to names, focus and contrast. Its other skills were not installed. |
| `pbakaus/impeccable` (11c0400) | Only the critique, audit, polish, harden, adapt, clarify and craft-floor reference texts were copied. Its scripts and hooks were not installed or run. |
| `leonxlnx/taste-skill` (033b4aa) | Rejected: it declares a Stop hook that runs a script, and ships many scripts. |
| `nextlevelbuilder/ui-ux-pro-max-skill` (c5bf3c9) | Rejected: built around bundled scripts, and overlaps the skills above. |
| `JaimeJunr/claude-code-frontend-skills` (fa8acd9) | Not installed: a large collection with hooks. Only its size and layout were looked at. |
| `anthropics/skills` `webapp-testing` | Not installed: it is Playwright based, which is not present. Browser checks used local scripts that drive headless Chrome. |

No third-party script was run. The clones were used for reading only.

## Deliberate exception

The narrow-screen navigation drawer slides in over 180ms. The no-slop checklist advises against slide motion; a modal drawer is the case where it helps, and reduced motion turns it off.
