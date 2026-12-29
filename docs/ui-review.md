# UI review: frontend productization (2026-12-29)

Checklist: `no-slop-ui` 0.8.3, `examples/review-checklist.md`. This is a review by the author of the change, not an independent one. No numeric score is given.

## Evidence

- Browser checks (headless Chrome), 245 passed, 0 failed: seven console routes, the landing page and the demo at 1920x1080, 1440x900, 1280x800, 768x1024, 390x844 and 375x812, light and dark, for horizontal overflow and console errors; plus key behaviours and keyboard navigation.
- All 10 demonstration scenarios run at 1440 and 375, no overflow. Blocked scenarios log the expected 422.
- Contrast computed from tokens: the 15 text pairs checked are at least 4.79:1 light and 5.26:1 dark. Input borders are 3.38:1 and 3.58:1.

## Verdict per screen

| Screen | Verdict | Note |
|---|---|---|
| Overview | PASS | Snapshot counts only. No time series, because the API has none. |
| Privacy Playground | PASS | Analyse, blocked and send paths exercised. |
| Request Inspector | PASS | Long lists have a row limit but no paging. |
| Policy Studio | REVISE | Edit and discard exercised. Saving a version was not exercised in the browser. |
| Privacy Evidence | PASS | Export generated from the screen. |
| Evaluation Lab | PASS | Run stays disabled; documented holdout v6 figures match their source. |
| API reference | REVISE | Copy buttons are present but clipboard copying was not exercised. |
| Landing page | PASS | No server offers both the demo and the console; the page says so. |
| Restricted demonstration | PASS | All scenarios run. |

## Not tested

Screen readers, Safari, Firefox, real touch devices, 200% zoom, focus trapping inside the mobile drawer (focus can leave it with Tab).

## Found during review, outside the frontend

In demonstration scenario FR-02 the gateway's reply scan returns the mock provider's own words as `[REDACTED:ORGANIZATION]`, although the scenario is meant to pass unchanged. The response body contains this, so it is gateway behaviour. Not changed here: a change under `gds/*.py` needs a new benchmark manifest revision.

The detector also labels the word "IBAN" as ORGANIZATION in the sample sentences.
