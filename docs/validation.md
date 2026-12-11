# Scientific and Software Validation

The project distinguishes software correctness from
scientific predictive performance.

## Automated validation

From the repository root, activate the project environment
and execute:

    python -m scripts.run_validation

This command evaluates the main test suite, electricity
regression tests, original dashboard smoke test, and
alternative dashboard startup.

Full validation requires the original IM3 dataset and
the archived electricity benchmarking study inputs.

## Scientific validation methods

- Facility energy: mathematical boundary conditions
  and input validation.
- Climate-adjusted PUE: empirical coefficient calibration.
- Temporal simulation: compound growth, annual resource
  accounting, and cumulative state transitions.
- Electricity regression: grouped and geographic
  cross-validation.
- Ridge regression: nested grouped hyperparameter selection.
- Water regression: in-sample goodness of fit.
- Watershed clustering: PCA and clustering diagnostics.
- Random Forest: stratified cross-validation against
  existing K-Means labels.
- Prediction uncertainty: group-aware split conformal
  prediction.

Passing software tests does not establish scientific
generalization or causal environmental relationships.

Refer to the scientific documentation for quantitative
results, uncertainty, and interpretation limitations.
