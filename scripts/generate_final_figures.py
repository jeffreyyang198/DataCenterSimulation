"""Generate figures from the final national simulation."""

from pathlib import Path
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

SOURCE = (
    ROOT / "outputs"
    / "stateful_community_resource_summary_2023_2030.csv"
)

DESTINATION = ROOT / "outputs/figures/final"


def main():

    data = pd.read_csv(SOURCE)

    central = data.loc[
        data["epri_scenario"].eq("moderate")
        & data["aqueduct_scenario"].eq("business_as_usual")
    ].sort_values("year")

    assert central["year"].tolist() == list(range(2023, 2031))

    DESTINATION.mkdir(parents=True, exist_ok=True)

    specifications = [
        (
            "total_projected_energy_mwh",
            1e6,
            "Annual Electricity Consumption",
            "Electricity (TWh)",
            "national_electricity",
        ),
        (
            "annual_co2_metric_tonnes",
            1e6,
            "Annual Carbon Emissions",
            "CO2 (million metric tonnes)",
            "national_carbon_emissions",
        ),
        (
            "annual_direct_water_m3",
            1e6,
            "Annual Direct Water Consumption",
            "Water (million cubic meters)",
            "national_direct_water",
        ),
        (
            "annual_water_scarcity_footprint_m3_eq",
            1e9,
            "Annual Water Scarcity Footprint",
            "WSF (billion m3-equivalent)",
            "national_water_scarcity",
        ),
    ]

    for column, scale, title, ylabel, filename in specifications:

        fig, ax = plt.subplots(figsize=(7, 4.5))

        ax.plot(
            central["year"],
            central[column] / scale,
            marker="o",
            color="#216478",
            linewidth=2,
        )

        ax.set_title(title)
        ax.set_xlabel("Year")
        ax.set_ylabel(ylabel)
        ax.set_xticks(central["year"])
        ax.grid(alpha=0.2)

        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

        fig.text(
            0.5, 0.02,
            "Central screening scenario; modeled estimates.",
            ha="center",
            fontsize=8,
        )

        fig.tight_layout(rect=(0, 0.05, 1, 1))

        output = DESTINATION / f"{filename}.png"

        fig.savefig(
            output,
            dpi=300,
            bbox_inches="tight",
        )

        plt.close(fig)

        print(f"Generated: {output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
