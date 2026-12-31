# UI review: demonstration page in React (2026-12-29)

Same markup, classes and text as before; the behaviour moved from `demo.js` to React. Demo scenarios, masked and blocked results and the restricted server's file list were checked in the browser and by tests. Verdict unchanged: PASS.

---

# UI review: move to Next.js, pause control removed (2026-12-29)

The console was rewritten in React, and the landing and demonstration pages are now rendered by Next.js, with the same stylesheet and markup. Checked on the built files: regression suite 394 passed, 6 skipped; functional checks 61 passed, 0 failed (the script now sends bubbling input events, which React needs); text contrast and name sweep at 1440 and 375 px, 2,375 text elements per theme, 0 findings; Back, Forward and deep links work without a reload; no sideways scroll at 390 px; interface lint 0 FAIL, 3 REFLEX, 1 NOTE (word count).

The landing animation now plays once. No timed animation was still running 5.3 seconds after load, so no pause control is needed for moving content.

Verdicts: console screens PASS, landing PASS, demonstration PASS. Internal review only; no independent review. Not tested: screen readers, Safari, Firefox, touch devices, 200% zoom.

---

# UI review: black and green palette (2026-12-29)

Checked again on the new palette: regression suite 383 passed, 6 skipped; functional checks 61 passed, 0 failed; sweep at 1440 and 375 px, 2,081 text elements per theme setting, 0 findings (decorative hex columns excluded); interface lint 0 FAIL, 3 REFLEX (the third is the gradient headline, which is intended). The console and demonstration now open dark; the landing page is dark only. Verdicts per screen below are unchanged: PASS.

---

# UI review: v7 design pass (2026-12-29)

Internal review against design and accessibility checklists, with a second internal pass from screenshots only. No independent review.

## Evidence

- Functional and keyboard checks in headless Chrome against a fresh local instance: 61 passed, 0 failed. New checks cover linked placeholders, the copy of the masked text, the policy rules form (one line changes per control, weaker changes named, reverting restores the text exactly, a save is read back), inspector paging, the diagram and the evaluation chart.
- Regression suite: 383 tests pass and 6 are skipped (withheld dataset). One run failed `test_uppercase_nonce_is_not_treated_as_placeholder`, which is intermittent: it upper-cases a random hexadecimal nonce, which changes nothing when the nonce is all digits. No Python file changed in this pass.
- Sweep at 1440 and 375 px in light and dark: 2,383 text elements measured per theme, 0 contrast findings, no unnamed control, no horizontal overflow. Decorative `aria-hidden` glyphs in the hero are excluded.
- Viewports captured: 1920, 1440, 1280, 820, 390, 375 px, and 720 px wide as a stand-in for 200% zoom. At 1280x800 the headline, actions and the whole signature stage are visible without scrolling.
- Animation runs, the pause control holds the frame, and reduced motion shows the final state with nothing running.
- Real headless clipboard read back the masked text. The evidence Markdown was saved to disk, contained the limitations and no sample values. The Ollama path ran; the provider pane held placeholders only.
- Interface lint of the landing page: 0 FAIL, 2 REFLEX, 0 WARN, 1 NOTE.

## Findings from the screenshot pass

Fixed: evaluation chart painted over its table (class name clash), missing side margins on tablet and zoomed widths, nav not aligned with content, blank screenshot in full-page capture, guide contents overlapping text, glyph column struck through, ragged phone toolbar, small guide diagram, missing scale text on the Overview chart. Kept: the sticky save bar in Policy Studio (given a shadow so it reads as an overlay), and the dark diagram in the light theme.

## Verdict per screen

| Screen | Verdict | Note |
|---|---|---|
| Landing page | PASS | The hero animation is labelled as an illustration; its model reply is written for the picture. |
| Privacy Playground | PASS | Workbench with linked values and placeholders. |
| Policy Studio | PASS | Rules form for action and threshold; other fields stay YAML. |
| Request Inspector | PASS | Pages over loaded rows only and says so. |
| Overview, Evidence, API Reference | PASS | Shell and theme changes only. |
| Evaluation Lab | PASS | Chart separates configurations not offered here. |
| Integration Guide | PASS | Adds the request path diagram. |
| Restricted demonstration | PASS | Result fades in; scenarios and limits unchanged. |

## Not tested

Screen readers, Safari, Firefox, real touch devices, real browser zoom, the operating system clipboard outside headless Chrome.

---

# UI review: frontend productization (2026-12-29)

Internal review against design, accessibility and web interface checklists. No independent review.

## Evidence

- Functional and keyboard checks in headless Chrome against a fresh local instance: 45 passed, 0 failed. They cover missing and wrong key, English, German and French detection, allow preview, mask and block, restore, stale result, inspector filter and arrow keys, policy discard, invalid save and valid save, evidence export, disabled evaluation run, command palette, theme, sidebar collapse, mobile drawer focus, and the demonstration server's refusal of console and admin routes.
- Sweep of eight console screens, the landing page and the demonstration at 1440 and 375 px in light and dark: 5,948 text elements measured, no contrast finding (4.5:1, or 3:1 for large text), no unnamed control, one `h1` per page, no horizontal page overflow. Disabled controls and stale results are excluded from the contrast measurement.
- Horizontal overflow also checked at 1920, 1280, 768 and 390 px. One 8 px overflow found on Overview at 1280 and fixed.
- Also run against the live console: the Ollama path from the Playground (the provider pane held placeholders only), the copy button (clipboard call intercepted) and the evidence download (file name and content intercepted).
- A second pass over the screenshots found and fixed: a landing sentence that said provider replies are never scanned for names and places (the default strict profile does scan them), a clipped latency column, meaningless one-item bars in the request detail, a repeated disclaimer and raw timestamps on Evidence, unequal panel heights on Overview, a run-on activity line and a debug-style label on the demonstration, and a long phone scenario list.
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
| Restricted demonstration | PASS | No free input. Phone list is one row per scenario. |

## Not tested

Screen readers, Safari, Firefox, real touch devices, browser zoom at 200%, the real system clipboard.

## Outside the frontend

The detector labels the word "IBAN" as ORGANIZATION in the sample sentences, and the landing page says so.

## Privacy platform screens (2026-12-31)

Checked against a running server in headless Chrome at 1440×900, with some screens also at 375 px and in the light
theme. No console errors and no page-level horizontal overflow. The one 404 was the missing favicon.

| Screen | Verdict | Note |
|---|---|---|
| Landing page | PASS | New headline and one section on the API, comparison and gate. The illustration was corrected to four detections. |
| Privacy Playground, Privacy API mode | PASS | Detect, redact, check; request and response shown; Copy passes the right text (clipboard call stubbed). |
| Evaluation Lab | PASS | Comparison and gate run live; both downloads wrote files. Tables scroll inside their panel at 375 px. |
| Policy Studio, Privacy-as-Code | PASS | Validate and gate on a draft, without saving. Rule editing is unchanged from the earlier REVISE. |
| Overview | PASS | Recorded metrics and latest reports. Sparse data gives a sparse chart. |
| Request Inspector | REVISE | Privacy calls show as "Analysed". Admin actions such as a gate run still show "Answered". |
| Integration Guide and API Reference | PASS | New routes, SDK, command line and CI sections. |

Not tested: screen readers, full keyboard order, Safari, Firefox, touch devices, 200% zoom, the real clipboard.
The note below about the word "IBAN" no longer applies: the detector now ignores a bare field label.

