# Author: Meilin Scott
# Date: 12/10/2026

# This file uses Table 1 and Table 3 in the Results excel file from the Siddik et al (2021) paper "The environmental footprint of data centers in the United States"
# Data available to download here: https://doi.org/10.7294/14504913
# Water footprint, water scarcity footprint, characterization factor

# load in packages
import pandas as pd
import numpy as np
import os
from pathlib import Path

import matplotlib.pyplot as plt
import seaborn as sns

import statsmodels.api as sm

plt.style.use("default")

def run_wsf_regression(
    table1_path,
    table3_path,
    output_path="wsf_regression_observed_vs_predicted.png"
):
    """
    Input: csv file paths for table 1 and table 3
    Output: linear regression model predicting water scarcity footprint (WSF) from water footprint (WF), carbon footprint (CF), and characterization factor which represents water availability
    """
    # 1. Load datasets
    table1 = pd.read_csv(table1_path, header=2)
    table3 = pd.read_csv(table3_path)

    # 2. Extract characterization factor
    table1_small = table1[["HUC8 Subbasin", "Characterization Factor"]].copy()

    # rename column to match table 3
    table1_small = table1_small.rename(columns={"HUC8 Subbasin": "HUC8"})

    # 3. Merge tables
    merged_df = table3.merge(table1_small, on="HUC8", how="inner")

    # 4. Clean missing values
    # create modeling dataset (with missing values removed)
    model_df = merged_df[
        [
            "WSF_1MW_DC",
            "WF_1MW_DC",
            "CF_1MW_DC",
            "Characterization Factor"
        ]
    ].dropna()

    # 5. Build regression dataset

    # define predictors
    X = model_df[
        [
            "WF_1MW_DC",
            "CF_1MW_DC",
            "Characterization Factor"
        ]
    ]
    
    # define response variable
    y = model_df["WSF_1MW_DC"]
    
    # add intercept term
    X = sm.add_constant(X)

    # 6. Fit model
    model = sm.OLS(y, X).fit()

    # 7. Generate predictions
    predictions = model.predict(X)

    # 8. Generate and save figure
    plt.figure(figsize=(7,7))

    plt.scatter(
        y,
        predictions,
        alpha=0.5
    )

    plt.plot(
        [y.min(), y.max()],
        [y.min(), y.max()],
        color="red",
        linestyle="--",
        linewidth=2,
        label="Perfect Prediction"
    )

    plt.xlabel("Observed WSF")
    plt.ylabel("Predicted WSF")
    plt.title("Observed vs Predicted Water Scarcity Footprint")
    plt.legend()

    plt.tight_layout()

    plt.savefig(
    output_path,
    dpi=300,
    bbox_inches="tight"
    )

    plt.close()

    # 9. Return model
    return model

def main():
    root = Path(__file__).resolve().parents[3]

    table1_path = root / "data/reference/siddik/table1.csv"
    table3_path = root / "data/reference/siddik/table3.csv"

    output = (
        root / "outputs/figures/water/"
        "wsf_regression_observed_vs_predicted.png"
    )

    output.parent.mkdir(parents=True, exist_ok=True)

    model = run_wsf_regression(
        table1_path,
        table3_path,
        output_path=output
    )

    print(model.summary())


if __name__ == "__main__":
    main()
