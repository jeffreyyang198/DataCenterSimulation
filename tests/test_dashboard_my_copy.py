"""
Author: Diya Patidar
AI-assisted: yes (to be reviewed by Diya Patidar)

Tests for the hypothetical-site arithmetic in src/dashboard_my_copy/extras.py.
No project data is loaded.
"""

import pandas as pd
import pytest

from src.dashboard_my_copy.extras import (HOURS_PER_YEAR, complete_sites, distance_km,
                                          hypothetical_numbers, per_mwh_rates)


def reference_site(**overrides):
    row = {'projected_energy_mwh': 1000.0, 'annual_co2_metric_tonnes': 400.0,
           'annual_direct_water_m3': 1800.0, 'annual_water_footprint_m3': 5000.0,
           'annual_water_scarcity_footprint_m3_eq': 7000.0}
    row.update(overrides)
    return pd.Series(row)


def test_rates_are_per_mwh_of_the_reference_site():
    rates = per_mwh_rates(reference_site())
    assert rates['annual_co2_metric_tonnes'] == pytest.approx(0.4)
    assert rates['annual_direct_water_m3'] == pytest.approx(1.8)


def test_reference_without_electricity_is_refused():
    with pytest.raises(ValueError):
        per_mwh_rates(reference_site(projected_energy_mwh=0.0))


def test_hypothetical_by_hand():
    # 10 MW all year = 87,600 MWh; at 0.4 t/MWh that is 35,040 t CO2.
    values = hypothetical_numbers(10, per_mwh_rates(reference_site()))
    assert values['projected_energy_mwh'] == 10 * HOURS_PER_YEAR
    assert values['annual_co2_metric_tonnes'] == pytest.approx(35_040)
    assert values['annual_direct_water_m3'] == pytest.approx(157_680)


def test_non_positive_size_is_refused():
    with pytest.raises(ValueError):
        hypothetical_numbers(0, per_mwh_rates(reference_site()))


def test_distance_one_degree_of_latitude_is_about_111_km():
    assert distance_km(40.0, -80.0, [41.0], [-80.0])[0] == pytest.approx(111.2, abs=0.2)


def test_incomplete_sites_are_not_used_as_references():
    frame = pd.DataFrame([
        {**reference_site().to_dict(), 'temperature_mean_c': 15.0, 'aqueduct_water_stress': 0.2,
         'latitude': 40.0, 'longitude': -80.0},
        {**reference_site().to_dict(), 'temperature_mean_c': None, 'aqueduct_water_stress': 0.2,
         'latitude': 41.0, 'longitude': -80.0},
    ])
    assert len(complete_sites(frame)) == 1
