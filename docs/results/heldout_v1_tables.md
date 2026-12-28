# Phase 3 result tables (generated from docs/results/heldout_v1_baseline.json)

Dataset heldout_v1, SHA-256 f1d54b70180798c613557475df0b4e6b063a775682459e76cd5adb8ab9bae54a. Synthetic. Baseline, frozen before the first run, no tuning since. Exact span and type match unless stated.

| Type | Gold | Predicted | TP | Precision | Recall | F1 | Leaked to provider (sensitive gold) |
|---|---|---|---|---|---|---|---|
| API_KEY_LIKE | 18 | 12 | 12 | 1.0 | 0.6667 | 0.8 | 3/18 (0.1667) |
| BIC_CODE | 11 | 0 | 0 | – | 0.0 | – | 9/11 (0.8182) |
| CREDIT_CARD | 11 | 14 | 11 | 0.7857 | 1.0 | 0.88 | 0/11 (0.0) |
| DATE_OF_BIRTH | 18 | 0 | 0 | – | 0.0 | – | 15/18 (0.8333) |
| DE_TAX_ID | 11 | 2 | 2 | 1.0 | 0.1818 | 0.3077 | 8/11 (0.7273) |
| EMAIL_ADDRESS | 50 | 50 | 50 | 1.0 | 1.0 | 1.0 | 0/50 (0.0) |
| ES_DNI | 8 | 0 | 0 | – | 0.0 | – | 6/8 (0.75) |
| FR_NIR | 4 | 4 | 4 | 1.0 | 1.0 | 1.0 | 0/4 (0.0) |
| FR_SIREN | 7 | 7 | 7 | 1.0 | 1.0 | 1.0 | 0/7 (0.0) |
| FR_SIRET | 7 | 3 | 3 | 1.0 | 0.4286 | 0.6 | 0/7 (0.0) |
| IBAN_CODE | 46 | 44 | 44 | 1.0 | 0.9565 | 0.9778 | 2/46 (0.0435) |
| IP_ADDRESS | 22 | 24 | 22 | 0.9167 | 1.0 | 0.9565 | 0/22 (0.0) |
| IT_FISCAL_CODE | 1 | 0 | 0 | – | 0.0 | – | 1/1 (1.0) |
| LOCATION | 38 | 61 | 26 | 0.4262 | 0.6842 | 0.5253 | 5/38 (0.1316) |
| NL_BSN | 15 | 0 | 0 | – | 0.0 | – | 10/15 (0.6667) |
| ORGANIZATION | 32 | 75 | 12 | 0.16 | 0.375 | 0.2243 | 0/0 (None) |
| PASSPORT_NUMBER | 23 | 0 | 0 | – | 0.0 | – | 17/23 (0.7391) |
| PERSON | 150 | 175 | 138 | 0.7886 | 0.92 | 0.8492 | 5/150 (0.0333) |
| PHONE_NUMBER | 40 | 44 | 40 | 0.9091 | 1.0 | 0.9524 | 0/40 (0.0) |
| UK_NINO | 13 | 0 | 0 | – | 0.0 | – | 9/13 (0.6923) |

| Language | Precision | Recall | F1 | Leaked to provider |
|---|---|---|---|---|
| de | 0.6868 | 0.7764 | 0.7289 | 12/145 (0.0828) |
| en | 0.7778 | 0.6885 | 0.7304 | 51/177 (0.2881) |
| fr | 0.7018 | 0.663 | 0.6818 | 27/171 (0.1579) |
