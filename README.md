# Data Center Community Impact

A scientific programming project exploring how data centers
influence electricity consumption, carbon emissions, water
resources, and surrounding communities across the United States.

Our framework combines environmental datasets, mathematical
modeling, machine learning, and interactive visualizations
to investigate current and future data center resource demands.

## What You Can Explore

- Facility electricity consumption and climate-adjusted cooling.
- Environmental resource projections from 2023 to 2030.
- Watershed characterization using PCA, K-Means, and Random Forest.
- Electricity and water footprint regression models.
- Hypothetical facility predictions and uncertainty estimates.
- Interactive geographic dashboards.

### Dashboard website

Live site: https://datacentersimulation.onrender.com (the first load can take about a minute).

![California view of the dashboard: watersheds coloured by community-resource pressure, data center sites, and 2030 vs 2023 bars](docs/images/dashboard_california_example.png)

California, 2030, central scenario.

How to use it:
- Pick a scenario and year at the top, or press ▶ Play years.
- Click a state, then a watershed or a site dot.
- To add a data center, tick the box, set the MW and click the map.
- Use Back to state or Reset to U.S. to go back.

## Getting Started

Clone the repository and set up your Python environment:

```bash
git clone https://github.com/jeffreyyang198/DataCenterSimulation.git
cd DataCenterSimulation

python3.14 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### Launch the Dashboard

```bash
python -m src.dashboard.presentation
```

### Run a Scientific Example

```bash
python -m examples.hypothetical_facility --engineering-only
```

### Run the Tests

```bash
python -m pytest tests -q
```

Some analyses require additional source datasets.

## Repository Guide

| Directory | What's inside |
|---|---|
| `src/` | Scientific models, analysis, and dashboards |
| `data/` | Processed and reference datasets |
| `electricity_prediction/` | Electricity regression research |
| `examples/` | Executable scientific examples |
| `outputs/` | Results, figures, and validation reports |
| `tests/` | Automated tests |
| `docs/` | Scientific documentation |

## Learn More

- [Scientific Documentation](docs/index.md)
- [Results and Figures](outputs/README.md)
- [Data Sources](docs/data_sources.md)
- [Examples](examples/)

Our results are intended for exploratory scientific analysis
rather than definitive environmental predictions.

## Contributors

Developed collaboratively at Carnegie Mellon University by:

- Yeritmary Rodriguez Delgado
- Diya Patidar
- Meilin Scott
- Jeffrey Yang

Thank you for exploring our project!
