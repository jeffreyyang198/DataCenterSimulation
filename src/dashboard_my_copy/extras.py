"""Additions in Diya's copy of the dashboard; Yeritmary's src/dashboard is unchanged.

1. Resource bars: temperature, electricity and water footprint for whatever is
   selected (U.S., state, watershed or site), with the 2023 level marked.
2. Scenario comparison: the selection under all three screening scenarios.
3. Hypothetical site ("what if"): click a point in an eligible state and see
   what a new facility of a chosen size would use there.

How the hypothetical site is estimated (display-only, no new model):
  electricity  = average facility power (MW) x 8,760 h, the same every year
                 (a new site is not grown with EPRI; its size is the input)
  CO2, direct water, water footprint, scarcity-weighted footprint
               = electricity x the per-MWh rate of the NEAREST modeled site
                 in the same state for the chosen year and scenario
                 (grid emissions and grid water are regional, so the nearest
                 site's rates are the closest available local rates)
  temperature, water stress = the nearest modeled site's values
It is only offered where the data are dense enough: a state needs at least
MIN_COMPLETE_SITES sites with every value above, and the clicked point must
be within MAX_REFERENCE_KM of one of them. Population is not estimated (the
tract data were only gathered around existing sites).

Author: Diya Patidar
AI-assisted: yes (to be reviewed by Diya Patidar)
"""
from functools import lru_cache
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import shapely
from dash import html
from plotly.subplots import make_subplots

from .data import PAIRS
from .formatting import number

HOURS_PER_YEAR = 8760
MIN_COMPLETE_SITES = 20
MAX_REFERENCE_KM = 50
GRID_POINTS = 3000  # clickable points laid over a state while placing

# Colours from the existing dashboard palette (maps.py / dashboard.css).
INK, TEAL, ORANGE, BLUE, MUTED = '#203a43', '#226b7a', '#cc7335', '#4389a7', '#63777b'
SCENARIO_COLORS = {'lower_pressure': '#71a5b4', 'central': '#226b7a', 'higher_pressure': '#cc7335'}
SCENARIO_LABELS = {'lower_pressure': 'Lower', 'central': 'Central', 'higher_pressure': 'Higher'}
HYPO_COLOR = '#7b3fa0'

RATE_FIELDS = ['annual_co2_metric_tonnes', 'annual_direct_water_m3',
               'annual_water_footprint_m3', 'annual_water_scarcity_footprint_m3_eq']
COMPLETE_FIELDS = ['projected_energy_mwh', *RATE_FIELDS, 'temperature_mean_c', 'aqueduct_water_stress']


# --------------------------------------------------------------------------
# Pure calculations (tests/test_dashboard_my_copy.py)
# --------------------------------------------------------------------------

def distance_km(lat1, lon1, lats, lons):
    """Great-circle (haversine) distance from one point to many, in km."""
    lat1, lon1 = math.radians(lat1), math.radians(lon1)
    lats, lons = np.radians(np.asarray(lats, float)), np.radians(np.asarray(lons, float))
    a = (np.sin((lats - lat1) / 2) ** 2
         + math.cos(lat1) * np.cos(lats) * np.sin((lons - lon1) / 2) ** 2)
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def per_mwh_rates(reference):
    """CO2 and water per MWh at a modeled site (one row of site values)."""
    energy = reference['projected_energy_mwh']
    if not energy or pd.isna(energy) or energy <= 0:
        raise ValueError('Reference site has no electricity estimate')
    return {field: reference[field] / energy for field in RATE_FIELDS}


def hypothetical_numbers(mw, rates):
    """Annual quantities for a facility drawing `mw` on average all year."""
    if mw is None or mw <= 0:
        raise ValueError('Average facility power must be positive')
    energy = mw * HOURS_PER_YEAR
    return {'projected_energy_mwh': energy,
            **{field: energy * rate for field, rate in rates.items()}}


def complete_sites(frame):
    """Sites with every value a hypothetical estimate borrows."""
    return frame.dropna(subset=COMPLETE_FIELDS + ['latitude', 'longitude'])


# --------------------------------------------------------------------------
# Hypothetical site
# --------------------------------------------------------------------------

def eligible_states(data, year=2030, scenario='central'):
    frame = complete_sites(data.site_values(year, scenario))
    counts = frame.groupby('state_abbr').size()
    return sorted(counts[counts >= MIN_COMPLETE_SITES].index)


@lru_cache(maxsize=64)
def _grid(state_abbr, bounds, shape_wkb):
    shape = shapely.from_wkb(shape_wkb)
    west, south, east, north = bounds
    step = max(math.sqrt((east - west) * (north - south) / GRID_POINTS), 0.02)
    lon, lat = np.meshgrid(np.arange(west, east, step), np.arange(south, north, step))
    lon, lat = lon.ravel(), lat.ravel()
    inside = shapely.contains_xy(shape, lon, lat)
    return lat[inside], lon[inside]


def placement_grid(data, state):
    """Invisible clickable points covering the state (plotly gives no raw click coordinates)."""
    row = data.states.loc[data.states.state_abbr.eq(state)]
    if row.empty:
        return np.array([]), np.array([])
    shape = row.geometry.iloc[0]
    return _grid(state, tuple(np.round(shape.bounds, 4)), shapely.to_wkb(shape))


def estimate_hypothetical(data, hypo, mw, year, scenario):
    """Dict of results, or {'error': message}."""
    state, lat, lon = hypo['state'], hypo['lat'], hypo['lon']
    frame = complete_sites(data.site_values(year, scenario, state=state))
    if len(frame) < MIN_COMPLETE_SITES:
        return {'error': f'{state} has only {len(frame)} sites with complete data '
                         f'(at least {MIN_COMPLETE_SITES} needed).'}
    km = distance_km(lat, lon, frame.latitude, frame.longitude)
    nearest = int(np.argmin(km))
    if km[nearest] > MAX_REFERENCE_KM:
        return {'error': f'Nearest modeled site with complete data is {km[nearest]:.0f} km away '
                         f'(limit {MAX_REFERENCE_KM} km). Place it closer to existing sites.'}
    reference = frame.iloc[nearest]
    values = hypothetical_numbers(mw, per_mwh_rates(reference))
    state_total = frame.projected_energy_mwh.sum()
    return {**values, 'temperature_mean_c': reference.temperature_mean_c,
            'aqueduct_water_stress': reference.aqueduct_water_stress,
            'reference_site': reference.site_id, 'reference_km': float(km[nearest]),
            'state_share': values['projected_energy_mwh'] / state_total,
            'median_site_mwh': frame.projected_energy_mwh.median(),
            'state': state, 'lat': lat, 'lon': lon, 'mw': mw}


def hypothetical_panel(data, hypo, mw, year, scenario, placing, state):
    eligible = eligible_states(data)
    head = [html.H2('What if a new data center were built here?'),
            html.P('Hypothetical facility · not a real or planned site. Electricity is fixed by the size you '
                   'choose; CO₂ and water use the per-MWh rates of the nearest modeled site.', className='note')]
    if not hypo:
        if placing and state not in eligible:
            msg = (f'{state or "No state"} is not available. Hypothetical sites are offered in states with at least '
                   f'{MIN_COMPLETE_SITES} sites with complete data: ' + ', '.join(eligible) + '.')
        elif placing:
            msg = f'Click anywhere inside {data.state_names.get(state, state)} to place the site.'
        else:
            msg = 'Tick “Place a hypothetical site”, pick a state, then click the map. Available in: ' + ', '.join(eligible) + '.'
        return head + [html.P(msg)]
    result = estimate_hypothetical(data, hypo, mw, year, scenario)
    if 'error' in result:
        return head + [html.P(result['error'])]
    ref_name = data.site_identity.loc[result['reference_site'], 'site_name']
    rows = [('Location', f"{result['lat']:.3f}, {result['lon']:.3f} ({result['state']})"),
            ('Average facility power', f"{mw:,.0f} MW"),
            ('Electricity', number(result['projected_energy_mwh'], 'MWh')),
            ('Share of state data-center electricity', f"{result['state_share'] * 100:.1f}%"),
            ('Compared with the median modeled site', f"{result['projected_energy_mwh'] / result['median_site_mwh']:.1f}×"),
            ('Annual CO₂', number(result['annual_co2_metric_tonnes'], 'tonnes CO₂')),
            ('Direct water demand', number(result['annual_direct_water_m3'], 'm³')),
            ('Water footprint · direct + indirect', number(result['annual_water_footprint_m3'], 'm³')),
            ('Scarcity-weighted water footprint', number(result['annual_water_scarcity_footprint_m3_eq'], 'm³-eq')),
            ('Aqueduct water stress (nearest site)', number(result['aqueduct_water_stress'], 'ratio')),
            ('NASA mean temperature (nearest site)', number(result['temperature_mean_c'], '°C')),
            ('Nearby population', 'Not estimated for hypothetical sites'),
            ('Rates borrowed from', f"{ref_name if pd.notna(ref_name) else result['reference_site']} · {result['reference_km']:.0f} km away")]
    return head + [html.H3(f'{year} · {scenario.replace("_", " ")}'),
                   html.Dl([x for label, value in rows for x in (html.Dt(label), html.Dd(value))], className='metrics-list')]


def hypothetical_traces(data, state, hypo, placing):
    """Map traces: clickable placement grid and the hypothetical marker."""
    traces = []
    if placing and state:
        lat, lon = placement_grid(data, state)
        traces.append(go.Scattermap(lat=lat.tolist(), lon=lon.tolist(), mode='markers',
            marker={'size': 9, 'color': HYPO_COLOR, 'opacity': 0.04},
            customdata=[['place', float(a), float(o)] for a, o in zip(lat, lon)],
            hovertemplate='Click to place a hypothetical site<br>%{lat:.2f}, %{lon:.2f}<extra></extra>',
            name='Placement grid', showlegend=False))
    if hypo and hypo.get('state') == state:
        for size, colour in [(24, 'white'), (17, HYPO_COLOR)]:
            traces.append(go.Scattermap(lat=[hypo['lat']], lon=[hypo['lon']], mode='markers',
                marker={'size': size, 'color': colour, 'opacity': 1}, hoverinfo='skip' if colour == 'white' else None,
                hovertemplate='<b>Hypothetical site</b><extra></extra>',
                name='Hypothetical site', showlegend=colour != 'white'))
    return traces


# --------------------------------------------------------------------------
# Resource bars and scenario comparison
# --------------------------------------------------------------------------

def selection_series(data, selection, scenario):
    """2023-2030 values for the current selection: site, watershed, state or U.S."""
    state, huc, site = (selection.get(k) for k in ['selected_state', 'selected_huc8', 'selected_site'])
    rows = []
    for year in range(2023, 2031):
        if site:
            v = data.annual_lookup[(year, scenario)].loc[site]
            temp = v.temperature_mean_c
        elif huc:
            v = data.huc_lookup[(year, scenario)].loc[huc]
            temp = v.get('median_temperature_mean_c', np.nan)
        else:
            v = data.aggregate_lookup[(state, year, scenario)]
            temp = v['median_temperature_mean_c']
        rows.append({'year': year, 'temperature': temp,
                     'electricity': v['projected_energy_mwh'],
                     'water': v['annual_water_footprint_m3'],
                     'scarcity': v['annual_water_scarcity_footprint_m3_eq'],
                     'co2': v['annual_co2_metric_tonnes']})
    return pd.DataFrame(rows).set_index('year')


def scope_name(data, selection):
    state, huc, site = (selection.get(k) for k in ['selected_state', 'selected_huc8', 'selected_site'])
    if site:
        name = data.site_identity.loc[site, 'site_name']
        return name if pd.notna(name) else site
    if huc:
        return f'HUC8 {huc}'
    return data.state_names.get(state, 'United States')


def _pct(now, base):
    return 'n/a' if pd.isna(now) or pd.isna(base) or not base else f'{(now / base - 1) * 100:+.0f}% vs 2023'


def resource_bars(data, selection):
    year, scenario = int(selection['selected_year']), selection['selected_scenario']
    series = selection_series(data, selection, scenario)
    fig = make_subplots(rows=1, cols=3, horizontal_spacing=0.2,
                        subplot_titles=['Temperature', 'Electricity', 'Water'])
    specs = [('temperature', ORANGE, 1, '°C', lambda v: f'{v:.1f} °C'),
             ('electricity', TEAL, 1e6, 'TWh', lambda v: number(v * 1e6, 'MWh')),
             ('water', BLUE, 1e6, 'million m³', lambda v: f'{v:,.2f} M m³')]
    for col, (key, colour, scale, unit, label) in enumerate(specs, start=1):
        values = series[key] / scale
        now, base = values.loc[year], values.loc[2023]
        text = 'Not available' if pd.isna(now) else (f'{label(now)}<br>{_pct(now, base).replace(" vs 2023", "")}'
                                                    if key != 'temperature' else f'{label(now)}<br>{now - base:+.1f} °C')
        fig.add_trace(go.Bar(x=[unit], y=[0 if pd.isna(now) else now], marker_color=colour, text=[text],
                             textposition='outside', cliponaxis=False, hoverinfo='skip', width=0.55,
                             textfont={'size': 12}), row=1, col=col)
        if pd.notna(base):
            fig.add_hline(y=base, line_dash='dash', line_color=INK, row=1, col=col,
                          annotation_text='2023', annotation_position='bottom right')
        if values.notna().any():
            # Axis fixed across years so the bar visibly grows when playing.
            top = values.max()
            low = values.min() - 2 if key == 'temperature' else 0
            fig.update_yaxes(range=[low, (top + 2) if key == 'temperature' else top * 1.3], row=1, col=col)
    fig.update_layout(title={'text': f'{scope_name(data, selection)} · {year}<br><sup>dashed line = 2023</sup>',
                             'font': {'size': 15}},
                      template='plotly_white', height=640, showlegend=False,
                      margin={'l': 40, 'r': 10, 't': 90, 'b': 30},
                      font={'family': 'Arial, sans-serif', 'color': INK})
    return fig


def scenario_figure(data, selection):
    year = int(selection['selected_year'])
    fig = make_subplots(rows=1, cols=3, horizontal_spacing=0.09, column_widths=[0.44, 0.28, 0.28],
                        subplot_titles=['Electricity 2023–2030 (TWh)', f'Scarcity-weighted water · {year}',
                                        f'Annual CO₂ · {year}'])
    for scenario in PAIRS:
        series = selection_series(data, selection, scenario)
        colour, label = SCENARIO_COLORS[scenario], SCENARIO_LABELS[scenario]
        fig.add_trace(go.Scatter(x=series.index, y=series.electricity / 1e6, mode='lines+markers', name=label,
                                 line={'color': colour, 'width': 4 if scenario == selection['selected_scenario'] else 2},
                                 hovertemplate=label + ' %{x}: %{y:.3f} TWh<extra></extra>'), row=1, col=1)
        for col, key, unit in [(2, 'scarcity', 'm³-eq'), (3, 'co2', 'tonnes CO₂')]:
            value = series.loc[year, key]
            fig.add_trace(go.Bar(x=[label], y=[value], marker_color=colour, showlegend=False,
                                 text=[number(value, unit)], textposition='outside', cliponaxis=False,
                                 hoverinfo='skip'), row=1, col=col)
    fig.add_vline(x=year, line_dash='dot', line_color=ORANGE, row=1, col=1)
    fig.update_layout(title=f'{scope_name(data, selection)} · three screening scenarios',
                      template='plotly_white', height=360, legend={'orientation': 'h', 'y': -0.15},
                      margin={'l': 55, 'r': 20, 't': 70, 'b': 40},
                      font={'family': 'Arial, sans-serif', 'color': INK})
    fig.update_xaxes(dtick=1, row=1, col=1)
    return fig
