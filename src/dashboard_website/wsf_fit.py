"""Save the water-scarcity regression results for the dashboard website.

Runs Meilin Scott's run_wsf_regression() (src/model/water/wsf_regression.py)
unchanged on the Siddik et al. (2021) tables and writes the numbers the
website needs to wsf_regression_fit.json next to this file. The website only
reads that file, so Render never has to load statsmodels, seaborn or
matplotlib (the free plan has 512 MB of memory).

Re-run after the regression or its input tables change:
    python -m src.dashboard_website.wsf_fit

Author: Diya Patidar
Human reviewer: Diya Patidar
"""
import json
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).with_name('wsf_regression_fit.json')


def fit():
    """Run the regression and return plain numbers (no model objects)."""
    from src.model.water.wsf_regression import run_wsf_regression    # Meilin Scott's function, unchanged
    table1 = ROOT / 'data/reference/siddik/table1.csv'
    table3 = ROOT / 'data/reference/siddik/table3.csv'
    model = run_wsf_regression(table1, table3, output_path=Path(tempfile.gettempdir()) / 'wsf_regression.png')
    # Same merge her function does, only to know which watershed each fitted row is (for highlighting).
    t1 = pd.read_csv(table1, header=2)[['HUC8 Subbasin', 'Characterization Factor']].rename(columns={'HUC8 Subbasin': 'HUC8'})
    merged = pd.read_csv(table3).merge(t1, on='HUC8', how='inner')
    hucs = merged.loc[model.model.data.row_labels, 'HUC8'].astype(int).astype(str).str.zfill(8).tolist()
    return {'observed': [round(float(v), 6) for v in model.model.endog],
            'predicted': [round(float(v), 6) for v in model.fittedvalues],
            'hucs': hucs, 'params': {k: float(v) for k, v in model.params.items()},
            'pvalues': {k: float(v) for k, v in model.pvalues.items()},
            'rsquared': float(model.rsquared), 'nobs': int(model.nobs)}


if __name__ == '__main__':
    OUT.write_text(json.dumps(fit()))
    print(f'wrote {OUT}')
