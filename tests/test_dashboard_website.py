"""
Author: Diya Patidar

Tests for the hypothetical-site arithmetic in src/dashboard_website/extras.py.
No project data is loaded.
"""

import pandas as pd
import pytest

from src.dashboard_website.extras import (HOURS_PER_YEAR, complete_sites, distance_km,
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


# --- Added with panels B and C -------------------------------------------------

def test_tile_numbers_split_into_number_and_unit():
    from src.dashboard_website.extras import _split_number
    assert _split_number('876.0 GWh') == ('876.0', 'GWh')
    assert _split_number('11.52 million m³') == ('11.52M', 'm³')
    assert _split_number('170,249 tonnes CO₂') == ('170,249', 'tonnes CO₂')


@pytest.fixture(scope='module')
def dashboard_data():
    from src.dashboard_website.data import load_data
    return load_data()


def test_trend_panel_follows_the_selection(dashboard_data):
    from src.dashboard_website.callbacks import INITIAL
    from src.dashboard_website.extras import trend_figure
    site = sorted(dashboard_data.state_sites['AZ'])[0]
    for selection in [INITIAL, {**INITIAL, 'selected_state': 'AZ'},
                      {**INITIAL, 'selected_state': 'AZ', 'selected_huc8': '15050100'},
                      {**INITIAL, 'selected_state': 'AZ', 'selected_huc8': '15050100', 'selected_site': site}]:
        figure = trend_figure(dashboard_data, selection)
        assert len(figure.data) == 8            # 2 bands x 3 traces, stress, temperature
    assert 'Middle Gila' in trend_figure(dashboard_data, {**INITIAL, 'selected_state': 'AZ',
                                                          'selected_huc8': '15050100'}).layout.title.text


def test_saved_regression_matches_a_fresh_run():
    import json
    from pathlib import Path
    from src.dashboard_website import wsf_fit
    saved = json.loads(Path(wsf_fit.OUT).read_text())
    fresh = wsf_fit.fit()
    assert saved['nobs'] == fresh['nobs'] and saved['hucs'] == fresh['hucs']
    assert abs(saved['rsquared'] - fresh['rsquared']) < 1e-9


def test_meilin_regression_runs_unchanged_and_highlights_watershed():
    from src.dashboard_website.extras import wsf_regression_figure, wsf_regression_results
    fit = wsf_regression_results()
    assert fit['nobs'] == 2078 and round(fit['rsquared'], 2) == 0.84
    assert all(len(h) == 8 for h in fit['hucs'])
    figure = wsf_regression_figure({'selected_huc8': '15050100'})
    assert any('15050100' in (t.name or '') for t in figure.data)
