# Data sources and reproduction notes

## Fixed study snapshots

The original source inventory recorded some failed downloads in the initial environment. Subsequent acquisition on the researcher's computer succeeded for NYC and both CEC workbooks. Seattle was not included in the training cohort. The following records describe the actual inputs to the consolidated study, not the earlier download status.

| Source | Status and role | Source locator |
| --- | --- | --- |
| NYC building benchmarking | 729 candidate property-year rows, 2022–2025; 155 retained for modeling | https://data.cityofnewyork.us/d/5zyy-y8am ; https://data.cityofnewyork.us/resource/5zyy-y8am.json |
| California Energy Commission 2024 | Original workbook downloaded; 278 candidate rows | https://www.energy.ca.gov/media/12019 ; https://www.energy.ca.gov/sites/default/files/2025-10/2024_Download_ADA.xlsx |
| California Energy Commission 2025 | Original workbook downloaded; 273 candidate rows | https://www.energy.ca.gov/media/13355 ; https://www.energy.ca.gov/sites/default/files/2026-09/2025_Download_ADA.xlsx |
| IM3 data center atlas | Existing processed site inventory used for geographic context, not the regression target or gross area predictor | https://data.msdlive.org/records/p147s-4h760 ; team repository `data/processed/master_sites.csv` |
| ERA5-Land via Open-Meteo | 89 location-year records; matched to all 281 training observations; supplementary climate models | https://open-meteo.com/en/docs/historical-weather-api |
| Seattle benchmarking | Schema inspected, no observations used | https://data.seattle.gov/d/teqw-tu6e |

The two CEC workbooks jointly supply 126 modeled observations. Public accessibility does not by itself establish redistribution permission. No source-level data are included in this documentation update; review each provider's terms before redistribution. The two small CSVs in `recorded_results/` are derived aggregate results for model selection, not raw property records.

## Target and predictors

- NYC electricity: `electricity_use_grid_purchase_1` (grid purchase, kWh), divided by 1,000 for MWh. The similar `_2` field includes onsite renewable electricity and is **not** used.
- CEC electricity: `Electricity Use - Grid Purchase (kBtu)`, divided by 3,412.141633 for MWh.
- NYC area: `property_gfa_calculated_1` (calculated gross building floor area, ft²); CEC: `Property GFA - Calculated (Buildings) (ft²)`.
- Age: reporting year minus year built. Three observations have invalid construction years and are treated as missing age, not corrected arbitrarily. Imputation and scaling are fitted only on training folds.
- The primary model uses log gross area and age. Electricity intensity and other target-derived features are excluded from predictors. IM3 footprint area is not substituted for gross building area.

Screening: primary data-center use, positive finite area and electricity, at least 90% data-center space (with a small numerical tolerance), one building, no estimated energy readings, available meter alerts, complete calendar-year reporting and property ID. NYC additionally requires whole-property standalone reporting; equivalent scope flags are not enforced for CEC. Duplicate ID-year records are excluded. Groups link property IDs sharing normalized addresses. A reported intensity exceeding 8,760 kWh/ft²/year is flagged for review; the one flagged eligible record is preserved in the audit and excluded from the modeling cohort. This is an exploratory plausibility rule, not an independently certified physical threshold. The reported value was not corrected.

## Rebuild from archived raw files

The original raw files should be retained outside the tracked repository. Their SHA-256 checksums are:

| Filename | SHA-256 |
| --- | --- |
| `nyc_candidates.csv` | `20e9ac14216809a5305521bb9dc27b1a6fd054f3c105d5cc467ca65f29bf71d1` |
| `cec_2024.xlsx` | `54bb89b297404bb464a91cdca0e77e537b110e35659ec7827d657a7136a7b962` |
| `cec_2025.xlsx` | `63f7cc4a91b308134dac2f831a49b1f356e51467ed628549f64c7cd68779db26` |
| `master_sites.csv` | `57617212817f4993c03b98fcd00d133310e0d66c985d74e3ed96d7ad2b734a53` |
| `climate_features.csv` | `f777d1c03ec0f1e009b9969257fc569c2609092baca5edbd5d117a5cde7eb925` |

From `electricity_prediction/`, with the original raw source directory available:

```sh
python prepare_source_inputs.py --raw-dir /path/to/original/raw
python prepare.py
python feature_engineering.py
```

The first script checks the original disclosure hashes and rebuilds NYC/CEC candidate files in `data/`; the two following scripts generate the screening audit, training and feature tables. This workflow was checked against the archived raw files: all three reduced candidate tables and the 281-row feature table matched the archived tables when parsed. It has not been verified against fresh live downloads. For other snapshot versions, inspect schema and document new hashes rather than bypass the exact-study check.

For NYC acquisition, the original `02_acquire_and_review.ipynb` in the separate research archive requests Socrata metadata at `/api/views/5zyy-y8am.json`, selects property-type fields using the documented field names, queries exact `Data Center` classifications using case-insensitive comparisons, and paginates in `:id` order with a page size of 1,000. It writes the candidate CSV and schema. The CEC links above provide the archived workbooks. The revised `extract_cec.py` preserves the original workbook row numbers and selection logic without workstation-specific paths. Live snapshots may change; use the archived files for exact replication.

For the full test suite and supplementary climate experiments, restore the original `climate_features.csv` to `data/`. The archived `08_optional_climate.ipynb` retrieves ERA5-Land historical daily minimum/maximum temperatures in Fahrenheit, at latitude/longitude rounded to one decimal place for each reporting year, through Open-Meteo. Daily temperature is their midpoint. CDD65 and HDD65 sum the positive deviations above and below 65°F, respectively. Full-year records are checked for completeness. Climate variables are not required by the selected primary model, but the current final-predictor integration tests load them. The earlier nonlinear and uncertainty evaluation notebooks are retained in the original research archive, not refitted by the consolidated notebooks.

Copy the aggregate recorded metrics as described in README before running the consolidated notebooks and integration tests. Full independent reproduction of the extended experiments from a fresh clone without the archive has not yet been demonstrated.
