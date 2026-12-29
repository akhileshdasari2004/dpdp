# UI review: frontend productization (2026-12-29)

Checklists: `no-slop-ui` 0.8.3 review checklist, the bundled Vercel web interface guidelines, and the impeccable craft-floor reference. This is a review by the author of the change, not an independent one.

## Evidence

- Functional and keyboard checks in headless Chrome against a fresh local instance: 45 passed, 0 failed. They cover missing and wrong key, English, German and French detection, allow preview, mask and block, restore, stale result, inspector filter and arrow keys, policy discard, invalid save and valid save, evidence export, disabled evaluation run, command palette, theme, sidebar collapse, mobile drawer focus, and the demonstration server's refusal of console and admin routes.
- Sweep of eight console screens, the landing page and the demonstration at 1440 and 375 px in light and dark: 5,948 text elements measured, no contrast finding (4.5:1, or 3:1 for large text), no unnamed control, one `h1` per page, no horizontal page overflow. Disabled controls and stale results are excluded from the contrast measurement.
- Horizontal overflow also checked at 1920, 1280, 768 and 390 px. One 8 px overflow found on Overview at 1280 and fixed.
- Also run against the live console: the Ollama path from the Playground (the provider pane held placeholders only), the copy button (clipboard call intercepted) and the evidence download (file name and content intercepted).
- Regression suite: 383 passed, 6 skipped (withheld dataset).
- Browser console: the only errors are the expected 401, 404 and 422 responses of the refusal checks.

## Verdict per screen

| Screen | Verdict | Note |
|---|---|---|
| Landing page | PASS | Product preview is a transcription of demonstration scenario EN-01. |
| Overview | PASS | Time chart buckets loaded audit rows. Sparse data gives a sparse chart. |
| Privacy Playground | PASS | Four synthetic samples, analyse, send, block, mock and Ollama. |
| Request Inspector | PASS | Row limit, no paging. Filters are not kept in the URL. |
| Policy Studio | REVISE | Rules are grouped and readable, but editing is still raw YAML. |
| Privacy Evidence | PASS | Export and download content checked. |
| Evaluation Lab | PASS | Run disabled with one explanation. Leakage bars use a 0 to 100% scale. |
| Integration Guide | PASS | Copy button passes the code block to the clipboard call. |
| API Reference | PASS | Reorganised only; contracts unchanged. |
| Restricted demonstration | PASS | No free input. On a phone the scenario list is long before the result. |

## Scorecard

The author's subjective judgement against the brief's weights. It is not a measurement and not proof of quality. The brief's internal target of 90 is not met by this judgement.

| Criterion | Score | What holds it back |
|---|---|---|
| Visual craftsmanship | 17 of 20 | System face only; detail screens are plainer than the Playground. |
| Design system consistency | 13 of 15 | A few inline style attributes remain in console views. |
| UX and workflow quality | 17 of 20 | YAML editing; no paging; filters not linkable. |
| Enterprise product credibility | 13 of 15 | Single operator key, no settings screen, both by design of this build. |
| Responsive design | 8 of 10 | Phone tables hide or scroll columns. |
| Accessibility | 8 of 10 | No screen reader pass. |
| Functional completeness | 9 of 10 | The real system clipboard and a saved download were not checked. |
| Total | 85 of 100 | |

## Not tested

Screen readers, Safari, Firefox, real touch devices, browser zoom at 200%, the real system clipboard.

## Outside the frontend

The detector labels the word "IBAN" as ORGANIZATION in the sample sentences, and the landing page says so.
