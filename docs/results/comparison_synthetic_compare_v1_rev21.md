# Privacy engine comparison (synthetic data)

Dataset `synthetic_compare_v1`, 360 documents, 1084 labelled values.
SHA-256 `eb4db3d4394b221dd843bed2b8efadcfd96aab6a71acb19288b77d1df5a82e62`. Generated 2026-12-31T06:24:37+00:00 on macOS-26.6.2-arm64-arm-64bit.

These figures describe this synthetic set only. They are not a measure of accuracy on real traffic and not a statement about legal compliance.

## All labelled entity types

| Engine | Precision | Recall | F1 (exact) | Recall (relaxed) | Whole leak | Partial leak | Over-redaction | False redactions |
|---|---|---|---|---|---|---|---|---|
| GDPR Shield standard | 69.7% | 75.4% | 72.4% | 81.7% | 17.0% | 7.6% | 3.4% | 109 |
| GDPR Shield strict | 65.6% | 75.4% | 70.2% | 81.7% | 9.9% | 8.3% | 6.0% | 216 |
| Presidio, built-in recognizers for en/de/fr | 55.2% | 66.0% | 60.1% | 71.4% | 12.4% | 8.6% | 10.0% | 322 |
| Plain Microsoft Presidio | 52.1% | 61.7% | 56.5% | 67.2% | 16.0% | 9.1% | 10.5% | 349 |

## Shared entity types only

Types: PERSON, LOCATION, EMAIL_ADDRESS, PHONE_NUMBER, IBAN_CODE, CREDIT_CARD, IP_ADDRESS.

| Engine | Precision | Recall | F1 (exact) | Recall (relaxed) | Whole leak | Partial leak | Over-redaction | False redactions |
|---|---|---|---|---|---|---|---|---|
| GDPR Shield standard | 69.5% | 79.8% | 74.3% | 87.1% | 6.3% | 9.3% | 3.5% | 118 |
| GDPR Shield strict | 69.2% | 79.8% | 74.1% | 87.1% | 6.3% | 9.3% | 3.5% | 122 |
| Presidio, built-in recognizers for en/de/fr | 65.2% | 72.4% | 68.6% | 78.6% | 9.1% | 10.4% | 4.8% | 135 |
| Plain Microsoft Presidio | 64.7% | 70.9% | 67.7% | 77.1% | 10.6% | 10.4% | 4.8% | 135 |

## Whole-value plus partial leakage by language

|  | GDPR Shield standard | GDPR Shield strict | Presidio, built-in recognizers for en/de/fr | Plain Microsoft Presidio |
|---|---|---|---|---|
| de | 25.6% | 19.6% | 21.2% | 26.5% |
| en | 26.1% | 18.1% | 17.2% | 20.8% |
| fr | 21.9% | 16.9% | 24.6% | 28.0% |

## Whole-value plus partial leakage by entity type

|  | GDPR Shield standard | GDPR Shield strict | Presidio, built-in recognizers for en/de/fr | Plain Microsoft Presidio |
|---|---|---|---|---|
| API_KEY_LIKE | 31.2% | 31.2% | 90.6% | 90.6% |
| CREDIT_CARD | 0.0% | 0.0% | 21.7% | 73.9% |
| DATE_OF_BIRTH | 35.2% | 32.4% | 18.3% | 18.3% |
| DE_TAX_ID | 54.5% | 36.4% | 54.5% | 81.8% |
| EMAIL_ADDRESS | 0.0% | 0.0% | 0.0% | 0.0% |
| ES_DNI | 53.3% | 53.3% | 26.7% | 60.0% |
| FR_NIR | 0.0% | 0.0% | 72.7% | 72.7% |
| IBAN_CODE | 0.0% | 0.0% | 1.5% | 1.5% |
| IP_ADDRESS | 0.0% | 0.0% | 0.0% | 0.0% |
| IT_FISCAL_CODE | 0.0% | 0.0% | 0.0% | 64.3% |
| LOCATION | 39.0% | 37.7% | 46.1% | 46.1% |
| NL_BSN | 100.0% | 66.7% | 33.3% | 83.3% |
| ORGANIZATION | 90.2% | 25.6% | 23.2% | 23.2% |
| PASSPORT_NUMBER | 25.0% | 10.0% | 50.0% | 50.0% |
| PERSON | 18.7% | 17.8% | 16.6% | 16.6% |
| PHONE_NUMBER | 4.3% | 4.3% | 3.2% | 3.2% |
| UK_NINO | 0.0% | 0.0% | 0.0% | 81.8% |

## Latency and restoration

| Engine | p50 ms | p95 ms | Documents | Exact restorations |
|---|---|---|---|---|
| GDPR Shield standard | 17.926 | 47.811 | 360 | 360 of 360 |
| GDPR Shield strict | 7.444 | 12.025 | 360 | 360 of 360 |
| Presidio, built-in recognizers for en/de/fr | 8.259 | 14.725 | 360 | not supported |
| Plain Microsoft Presidio | 6.118 | 10.255 | 360 | not supported |

## Definitions

- **exact**: A finding counts when type, start and end all equal a gold span.
- **relaxed**: A finding counts when the type matches and the spans overlap with IoU of at least 0.5.
- **whole_value_leakage**: Share of gold values with no character removed.
- **partial_leakage**: Share of gold values with some, but not all, non-space characters removed.
- **any_leakage**: Whole plus partial leakage: share of gold values that survive in any part.
- **character_leakage**: Share of sensitive non-space characters that are not removed.
- **over_redaction**: Share of non-sensitive non-space characters that are removed.
- **false_redactions**: Removed spans that touch no gold value.
