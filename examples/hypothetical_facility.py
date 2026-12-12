"""Reproduce the hypothetical facility example in the scientific documentation."""

import argparse
import json
from pathlib import Path

import pandas as pd

from src.model.energy.power_density import (
    estimate_rated_power_from_im3,
)
from src.model.energy.energy_model import (
    estimate_average_it_power,
    estimate_annual_facility_energy,
)
from src.model.climate.pue_climate import site_pue
from src.model.scenarios import TemporalScenario
from src.model.electricity.nonlinear_models import load_data
from src.model.electricity.final_predictor import (
    FinalPredictor,
    regional_burden,
)

ROOT = Path(__file__).resolve().parents[1]


def run_example(include_regression=True):

    # Hypothetical facility assumptions.
    footprint = 150000
    multiplier = 1.0
    density = 150
    utilization = 0.65
    idle_fraction = 0.30
    baseline_pue = 1.40
    building_age = 25
    cdd = 2000

    # Section 3.1: Facility energy modeling.
    rated = estimate_rated_power_from_im3(
        footprint,
        multiplier,
        density,
        "building",
    )

    average = estimate_average_it_power(
        rated,
        utilization,
        idle_fraction,
    )

    baseline = estimate_annual_facility_energy(
        average,
        baseline_pue,
    )

    # Section 3.2: Climate-adjusted PUE.
    calibration = json.loads(
        (ROOT / "data/processed/k_estimate.json").read_text()
    )

    k = calibration["k_fitted"]
    reference = calibration["reference_cdd_sites"]

    # Synthetic reference entries preserve the saved median CDD.
    climate = pd.DataFrame({
        "site_id": [
            "reference_1",
            "reference_2",
            "hypothetical",
        ],
        "cdd_annual": [
            reference,
            reference,
            cdd,
        ],
    })

    adjusted = site_pue(climate, {"fitted": k})

    adjusted_pue = float(
        adjusted.loc[
            adjusted.site_id == "hypothetical",
            "pue_k_fitted",
        ].iloc[0]
    )

    adjusted_energy = estimate_annual_facility_energy(
        average,
        adjusted_pue,
    )

    # Section 3.3: Illustrative temporal projection.
    scenario = TemporalScenario(
        name="hypothetical_growth",
        start_year=2023,
        end_year=2030,
        annual_growth_rate=0.05,
    )

    projection = []
    cumulative = 0.0

    for year in scenario.years:

        energy = adjusted_energy * scenario.growth_factor(year)
        cumulative += energy

        projection.append({
            "year": year,
            "annual_energy_mwh": energy,
            "cumulative_energy_mwh": cumulative,
        })

    results = {
        "inputs": {
            "footprint_sqft": footprint,
            "floor_area_multiplier": multiplier,
            "power_density_w_sqft": density,
            "utilization": utilization,
            "idle_fraction": idle_fraction,
            "baseline_pue": baseline_pue,
            "building_age": building_age,
            "hypothetical_cdd": cdd,
            "annual_growth_rate": 0.05,
        },
        "engineering_model": {
            "rated_it_power_mw": rated,
            "idle_it_power_mw": rated * idle_fraction,
            "average_it_power_mw": average,
            "baseline_facility_power_mw": average * baseline_pue,
            "baseline_energy_mwh": baseline,
            "climate_coefficient": k,
            "reference_cdd": reference,
            "adjusted_pue": adjusted_pue,
            "adjusted_facility_power_mw": average * adjusted_pue,
            "adjusted_energy_mwh": adjusted_energy,
            "energy_increase_pct": (
                (adjusted_energy / baseline - 1) * 100
            ),
        },
        "temporal_projection": projection,
    }

    # Sections 3.4 and 3.7: Regression and uncertainty.
    if include_regression:

        data = load_data(
            ROOT / "electricity_prediction",
            climate=True,
        )

        model = FinalPredictor().fit(data)

        prediction = model.predict_facility(
            gross_sqft=footprint * multiplier,
            building_age=building_age,
            region="CEC",
        )

        results["electricity_regression"] = {
            "observations": len(data),
            "property_groups": int(
                data.facility_group.nunique()
            ),
            "predicted_grid_mwh": float(
                prediction["predicted_grid_mwh"]
            ),
            "average_grid_mw": float(
                prediction["average_grid_mw_8760h"]
            ),
            "lower_grid_mwh": float(
                prediction["lower_grid_mwh"]
            ),
            "upper_grid_mwh": float(
                prediction["upper_grid_mwh"]
            ),
            "nominal_coverage": 0.90,
            "support_status": prediction["support_status"],
        }

        # Explicitly synthetic regional electricity baseline.
        burden = regional_burden(
            prediction,
            1_000_000,
            baseline_source="Synthetic illustrative baseline",
            region="Hypothetical region",
            year=2025,
        )

        results["regional_burden"] = {
            "baseline_grid_mwh": 1_000_000,
            "lower_increment_pct": float(
                burden["increment_pct_lower"]
            ),
            "central_increment_pct": float(
                burden["increment_pct_point"]
            ),
            "upper_increment_pct": float(
                burden["increment_pct_upper"]
            ),
        }

    results["interpretation"] = (
        "Engineering estimates represent total facility electricity. "
        "Regression estimates represent grid-purchased electricity. "
        "The facility inputs, growth rate and regional baseline are "
        "illustrative assumptions, not measured facility conditions."
    )

    return results


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--engineering-only",
        action="store_true",
        help="Run without the archived electricity regression dataset.",
    )

    args = parser.parse_args()

    results = run_example(
        include_regression=not args.engineering_only
    )

    filename = (
        "hypothetical_facility_engineering.json"
        if args.engineering_only
        else "hypothetical_facility_results.json"
    )

    output = ROOT / "outputs/examples" / filename

    output.parent.mkdir(parents=True, exist_ok=True)

    output.write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n"
    )

    print(json.dumps(results, indent=2, allow_nan=False))
    print("\nExample results saved to:")
    print(output.relative_to(ROOT))


if __name__ == "__main__":
    main()
