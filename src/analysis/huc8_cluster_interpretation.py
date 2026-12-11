# Interpret the existing HUC8 KMeans clusters with a random forest
# Run from the root directory: python3 -m src.analysis.huc8_cluster_interpretation
from __future__ import annotations

import json
import os
from pathlib import Path

# Keep scikit-learn on a single CPU core, as the rest of the project does.
os.environ.setdefault("LOKY_MAX_CPU_COUNT", "1")

import matplotlib

# Draw plots to files only, without opening a window
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import StratifiedKFold, cross_val_predict

# This file is in src/analysis/, so the repository root is two folders up
ROOT = Path(__file__).resolve().parents[2]

# Input files made by the existing HUC8 analysis
FEATURES_FILE = ROOT / "outputs" / "huc8_clustering_matrix_2030.csv"
CLUSTERS_FILE = ROOT / "outputs" / "huc8_clusters_2030.csv"

# Output files written by this script.
IMPORTANCE_FILE = ROOT / "outputs" / "huc8_cluster_feature_importance.csv"
GROUP_MEANS_FILE = ROOT / "outputs" / "huc8_cluster_feature_means.csv"
REPORT_FILE = ROOT / "outputs" / "huc8_cluster_interpretation_report.json"
FIGURE_FILE = ROOT / "outputs" / "figures" / "figure10h_cluster_feature_importance.png"

#Fixed random seed so the results are the same every run
SEED = 42
# Number of decision trees in the forest.
N_TREES = 500
# Number of cross-validation folds.
N_FOLDS = 5
# Number of times each feature is shuffled for permutation importance.
N_REPEATS = 30

# Display names for the feature columns, used in the tables and the plot.
COLUMN_NAMES = {
    "energy_2030_mwh": "Electricity demand (2030)",
    "scarcity_intensity_m3_eq_per_mwh": "Scarcity-weighted water intensity",
    "carbon_intensity_tonnes_per_mwh": "Electricity carbon intensity",
    "energy_growth_pct_2023_2030": "Demand growth 2023-2030",
    "prop_sites_high_water_stress": "Share of sites in high water stress",
    "unique_population_within_5km": "Population within 5 km",
    "temperature_mean_2030_c": "Mean temperature (2030)",
    "temperature_change_2023_2030_c": "Temperature change 2023-2030",
}


# Return the display name for a column, or the column itself if it has none
def display_name(column):
    if column in COLUMN_NAMES:
        return COLUMN_NAMES[column]
    return column


# Load the features (X), the cluster labels (y) and the cluster names
def load_data():
    #Read huc8 as text so leading zeros are kept, e.g. "01060001"
    X = pd.read_csv(FEATURES_FILE, dtype={"huc8": str})
    X = X.set_index("huc8")

    clusters = pd.read_csv(CLUSTERS_FILE, dtype={"huc8": str})
    clusters = clusters.set_index("huc8")

    # Watersheds with too little data were never clustered, so their cluster is blank.
    clustered = clusters.dropna(subset=["cluster"])

    # Every watershed in the feature file must have a cluster label.
    missing = X.index.difference(clustered.index)
    if len(missing) > 0:
        raise ValueError(f"{len(missing)} feature rows have no cluster label")

    # Put the labels in the same row order as the features
    y = clustered.loc[X.index, "cluster"]
    y = y.astype(int)

    # Build a dictionary of cluster number -> cluster label text.
    cluster_names = {}
    for huc8, row in clustered.iterrows():
        number = int(row["cluster"])
        if number not in cluster_names:
            cluster_names[number] = row["cluster_label"]

    return X, y, cluster_names


def main():
    X, y, cluster_names = load_data()
    print(f"{len(X)} watersheds, {X.shape[1]} features, {y.nunique()} clusters")

    # class_weight="balanced" stops the largest cluster from dominating
    forest = RandomForestClassifier(
        n_estimators=N_TREES,
        class_weight="balanced",
        random_state=SEED,
        n_jobs=1,
    )

    # Step 1: check that the forest reproduces KMeans on watersheds it has not seen.
    # Stratified folds keep all three clusters in each fold in the right proportions.
    folds = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    # Each watershed is predicted by a forest that was trained without it
    predicted = cross_val_predict(forest, X, y, cv=folds)
    # Balanced accuracy averages the accuracy of each cluster, so small clusters count equally.
    cv_score = balanced_accuracy_score(y, predicted)
    print(f"Cross-validated balanced accuracy: {cv_score:.3f}")

    # Step 2: train on all watersheds.
    forest.fit(X, y)

    # Shuffle one feature at a time and record how much the accuracy drops.
    # A bigger drop means a more important feature.
    result = permutation_importance(
        forest,
        X,
        y,
        n_repeats=N_REPEATS,
        scoring="balanced_accuracy",
        random_state=SEED,
    )

    #Collect one row of results per feature
    rows = []
    for i in range(len(X.columns)):
        column = X.columns[i]
        rows.append({
            "feature": column,
            "feature_name": display_name(column),
            "permutation_importance_mean": result.importances_mean[i],
            "permutation_importance_std": result.importances_std[i],
            # Built-in forest importance, kept for comparison
            "impurity_importance": forest.feature_importances_[i],
        })

    importance = pd.DataFrame(rows)
    importance = importance.sort_values("permutation_importance_mean", ascending=False)

    # Number the features 1, 2, 3, etc. from most to least important.
    ranks = []
    for position in range(len(importance)):
        ranks.append(position + 1)
    importance["rank"] = ranks

    importance.to_csv(IMPORTANCE_FILE, index=False)

    # Step 3: average each feature within each cluster to show direction.
    # The features are standardized, so 0 is the average watershed.
    # Positive means above average and negative means below average.
    means = X.groupby(y).mean()
    # Flip the table so there is one row per feature and one column per cluster.
    means = means.transpose()

    # Rename the cluster columns from 0, 1, 2 to cluster_0, cluster_1, cluster_2.
    new_column_names = []
    for cluster_number in means.columns:
        new_column_names.append(f"cluster_{cluster_number}")
    means.columns = new_column_names

    # Add a display name next to each feature
    display_names = []
    for column in means.index:
        display_names.append(display_name(column))
    means.insert(0, "feature_name", display_names)

    means.index.name = "feature"
    means.to_csv(GROUP_MEANS_FILE)

    # Step 4: count the watersheds in each cluster for the report.
    cluster_sizes = {}
    counts = y.value_counts().sort_index()
    for cluster_number, count in counts.items():
        cluster_sizes[int(cluster_number)] = int(count)

    #Save a short report of the run.
    report = {
        "watersheds": int(len(X)),
        "features": list(X.columns),
        "cluster_sizes": cluster_sizes,
        "cluster_labels": cluster_names,
        "cv_folds": N_FOLDS,
        "cv_balanced_accuracy": round(float(cv_score), 4),

        # Rows are the true KMeans clusters, columns are the forest's predictions
        "cv_confusion_matrix": confusion_matrix(y, predicted).tolist(),
        "n_trees": N_TREES,
        "permutation_repeats": N_REPEATS,
        "seed": SEED,
        "note": (
            "Random forest interpretation of existing KMeans groups; high accuracy "
            "is expected because KMeans was built from these same features."
        ),
    }
    
    with open(REPORT_FILE, "w") as file:
        
        json.dump(report, file, indent=2)

    # Step 5: bar chart of feature importance for the slide
    # Sort smallest first so the most important feature ends up at the top
    plot_data = importance.sort_values("permutation_importance_mean")

    figure, axis = plt.subplots(figsize=(8, 4.5))
    
    # Error bars show how much the importance varied across the shuffles
    axis.barh(
        plot_data["feature_name"],
        plot_data["permutation_importance_mean"],
        xerr=plot_data["permutation_importance_std"],
        color="#2f6f8f",
        capsize=3,
    )
    
    axis.set_xlabel("Drop in balanced accuracy when the feature is shuffled")
    axis.set_title("Features that separate the HUC8 watershed clusters (2030)")
    
    #Hide the top and right borders for a cleaner look
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    
    figure.tight_layout()

    # Create the figures folder if it does not exist yet
    FIGURE_FILE.parent.mkdir(parents=True, exist_ok=True)
    
    figure.savefig(FIGURE_FILE, dpi=220)
    
    plt.close(figure)

    #Print a summary to the terminal
    print("\nFeature importance:")
    summary = importance[["rank", "feature_name", "permutation_importance_mean"]]
    
    print(summary.to_string(index=False))

    print("\nWrote:")
    output_files = [IMPORTANCE_FILE, GROUP_MEANS_FILE, REPORT_FILE, FIGURE_FILE]
    for path in output_files:
        print(f"  {path.relative_to(ROOT)}")


# Run file only when this file is run directly, not when it is imported.
if __name__ == "__main__":
    main()
