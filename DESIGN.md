# GDPR Shield interface design

Applies to `gds/static/`: the operator console, the landing page and the restricted demonstration. Plain HTML, CSS and JavaScript. No build step, no new dependency, no external asset.

## Direction

A compact operational tool. Neutral zinc surfaces, one indigo accent, green, amber and red only for states. Thin borders, very light shadow. No gradients, glass, glow, hero art, customer logos or compliance badges.

## Tokens

Defined at the top of `style.css`, light and dark. The stored theme choice wins over the system setting.

| Group | Tokens |
|---|---|
| Surfaces | `--bg`, `--surface`, `--surface-sunken`, `--surface-hover` |
| Lines | `--border`, `--border-strong`, `--control-border` (inputs, at least 3:1) |
| Text | `--text`, `--text-muted`, `--text-subtle` |
| Accent | `--accent`, `--accent-hover`, `--accent-text`, `--accent-soft`, `--accent-border`, `--focus` |
| States | `--ok*`, `--warn*`, `--danger*`, `--mark-mask`, `--mark-block`, `--mark-allow` |
| Type | `--sans` (system stack), `--mono` for endpoints, IDs and JSON |
| Shape | `--r-control` 6px, `--r-panel` 8px |
| Motion | `--dur-fast` 150ms, `--dur-base` 200ms; all off under `prefers-reduced-motion` |

The mark is two vertical bars with a small bridge: text passing through a filter. It is inline SVG and uses `currentColor`.

## Components

Shell (grouped sidebar that collapses, drawer below 1024px, breadcrumb, gateway status), panel, metric strip, outcome bar, table, badge, notice, empty state, decision box, numbered pipeline step, annotated text, code block with copy control.

## Rules

- Every number on screen comes from an API response or a stored results document, and shows its denominator.
- A screen with no data says so. No series is drawn that the API does not provide.
- Server text is written with `textContent`. Never `innerHTML`.
- The admin key stays in `sessionStorage`. No key is ever rendered.
- An undetected value is never described as absent from the text.
- Unavailable features are labelled unavailable.
- New copy uses no em dashes, middle-dot separators or eyebrow labels.
- The public pages keep their CSP: the landing page runs no script, the demo allows no inline style.

## Skills used

| Source | Decision |
|---|---|
| `LeoStehlik/no-slop-ui` 0.8.3, commit `2f72bec34ecff4cdafceffb3a7e1f2c0295313d7` | Already installed in the development project. Its review checklist was applied; results in `docs/ui-review.md`. Its shadcn, Sonner and coss recipe stays rejected. |
| `anthropics/skills` (frontend-design, webapp-testing), `ui-ux-pro-max`, `impeccable`, `vercel-labs` web guidelines, `taste-skill`, `emilkowalski/skills`, `web-quality-skills`, `claude-code-frontend-skills` | Not installed and not reviewed. Nothing from them is in this code. No third-party script was run. |

Browser testing used project-local scripts that drive headless Chrome.

## Deliberate exception

The narrow-screen navigation drawer slides in over 200ms. The checklist advises against slide motion; a modal drawer is the case where it helps, and reduced-motion turns it off.
