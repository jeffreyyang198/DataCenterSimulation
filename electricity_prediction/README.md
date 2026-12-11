# Data center electricity prediction

Course research extension to DataCenterSimulation. This component fits supervised regression models to independently reported annual grid electricity, rather than training on the original simulation's calculated electricity estimates. It is an exploratory proof of concept, not a validated national planning tool.

## Research question and data

Can reported gross building floor area and building age predict annual grid electricity consumption at a data center? The fixed study cohort contains 281 property-year observations from 133 conservatively grouped properties (155 NYC observations and 126 California observations). One extreme reported intensity is excluded from modeling but preserved in the screening audit. See [data sources and reproduction notes](DATA_SOURCES.md) for definitions, source snapshots, checksums, screening rules and limitations.

The primary model is least squares on log(grid MWh), with log(gross building ft²) and building age as predictors. Predictions are retransformed with a training-only smearing correction. The input area is reported gross building area, not an IM3 footprint. Missing age is imputed using training data only. Facility groups stay together in the validation splits. The primary model does not use location as a fitted predictor.

## Four core notebooks

| Notebook | Purpose |
| --- | --- |
| `01_data_preparation.ipynb` | Rebuild screened observations and independent features from saved source tables |
| `02_regression_implementation.ipynb` | Demonstrate least squares and the selected regression implementation |
| `03_model_evaluation.ipynb` | Fit and compare models with grouped five-fold and geographic holdout validation; display recorded supplementary experiments |
| `04_hypothetical_facility.ipynb` | Fit the selected predictor, calibrate prediction intervals, calculate illustrative regional burden and optionally read existing watershed context |

## Run locally

Run these commands from `electricity_prediction/`. Create or activate a compatible Python environment, then install dependencies:

```sh
python -m pip install -r requirements.txt
mkdir -p data outputs reference_results
```

The raw/processed property-level data and generated predictions are intentionally not tracked in Git while redistribution terms are being reviewed. Obtain the study snapshots from the course research archive, subject to applicable permissions. A clone alone does not contain all inputs. See `DATA_SOURCES.md` for rebuilding the candidate tables from raw snapshots.

For the original local consolidated archive, substitute its path for `ARCHIVE`:

```sh
ARCHIVE=/path/to/electricity_core
rsync -av --ignore-existing "$ARCHIVE/data/" data/
cp recorded_results/conformal_metrics.csv reference_results/
cp recorded_results/nonlinear_metrics_climate.csv reference_results/
cp recorded_results/conformal_metrics.csv outputs/
cp recorded_results/nonlinear_metrics_climate.csv outputs/
```

`recorded_results/` contains aggregate historical validation results, not facility-level data. These supplementary experiments are not refitted by Notebook 03. Preserve the original research lab and raw files separately. To repeat those earlier experiments, use the archived phase notebooks 08–11 and their associated modules. A new live download may differ from the fixed study snapshot.

Optional watershed context: set `DC_TEAM_REPO` to a local team checkout with the existing HUC8 files and, if available, the generated Random Forest interpretation files. Example: `export DC_TEAM_REPO=/path/to/team_checkout`. Without that setting, Notebook 04 tries the enclosing repository. It does not execute or merge the Random Forest branch. The watershed lookup reads the existing cluster and global feature importance; it does not predict a cluster change or environmental harm after construction.

```sh
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=3600 \
  01_data_preparation.ipynb 02_regression_implementation.ipynb \
  03_model_evaluation.ipynb 04_hypothetical_facility.ipynb
python -m unittest test_multivariate test_watershed_context test_final_predictor -v
```

The final-predictor tests are data-dependent integration tests: they require `data/electricity_features.csv`, `data/climate_features.csv`, and the two evaluation CSVs in `outputs/`. The two other test modules can run without study data. The 13 tests passed locally, and all four notebooks executed in the electricity-prediction worktree. Capture the installed software versions with `python -m pip freeze > outputs/environment_versions.txt` when reproducing results.

## Recorded results

Fixed cohort, full-training grouped five-fold evaluation (GWh/year; lower error is better):

| Model | MAE | RMSE | R² |
| --- | ---: | ---: | ---: |
| OLS, area only | 16.38 | 30.51 | 0.132 |
| OLS, area + age | 14.77 | 28.23 | 0.257 |
| Ridge, area + age | 14.55 | 28.19 | 0.259 |
| Log regression, area + age | 12.85 | 27.68 | 0.285 |
| Median intensity baseline | 13.07 | 31.82 | 0.055 |

The selected log model reduces RMSE by 9.3% relative to area-only OLS. Its geographic holdout R² is -0.063. A separate experiment withholding calibration groups yielded grouped R² 0.280, RMSE 27.78 GWh, and 89.5% empirical group-level coverage at a nominal 90% level (56.4% geographic coverage). Do not mix the two evaluation protocols or interpret R² as percent accuracy. Gamma regression achieved lower grouped RMSE in the earlier full-training experiment; the selected log model had the lowest grouped RMSE among the four candidates in the calibration-withheld comparison and was preferred for interpretability. The supplementary climate-aware gradient boosting model had the highest empirical interval coverage in that comparison.

Illustrative facility: 150,000 ft², age 25 years, California cohort. Predicted grid electricity: 28.50 GWh/year, equivalent to 3.25 MW average grid load on an 8,760-hour basis. Nominal 90% prediction interval: 2.63–309.21 GWh. Existing HUC8 18070105, cluster 1, is context only. Regional electricity burden uses an explicitly synthetic 1,000,000 MWh/year baseline. These numbers are not a validated forecast of a real facility or peak load.

## Limitations and attribution

Reported grid purchases are not total facility electricity where onsite supply is used. Reporting quality, facility differences, missing workload and equipment information, wide prediction intervals, geographic distribution shift and repeated model comparison on the same cohort constrain generalization. Independent external validation is still needed. The hypothetical facility example is not evidence of a causal impact. The water model and dashboard-wide integration are not part of this electricity component.

The original DataCenterSimulation team retains authorship of its data pipeline, baseline simulation, watershed analysis and dashboard. Watershed Random Forest interpretation is a separate team contribution (`random-forest`, commit `3adf9288f06c88b3ec3b5a1b3fcea6dcba2646b6`). Its balanced accuracy of 0.9712 measures reproduction of existing K-Means labels, not independently observed harm. The electricity extension was developed with AI assistance; disclose that assistance according to course rules, verify and understand the implementation, and do not claim authorship of code you did not write.
