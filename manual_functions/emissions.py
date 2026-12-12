import math
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
# estimate_demand()
#
# MW_peak = peak electrical power drawn by the facility, in megawatts (MW)
# MWh_annual = total electricity consumed over a full year (8,760 hours), in MWh
# IT_MW = critical IT computing load of the data center, in MW
# PUE = Power Usage Effectiveness (total facility power / IT equipment power; >= 1.0)
# LF = load factor (average load divided by peak load, 0.0 to 1.0)
# A = floor area of the facility, in square feet (sqft)
# D_w = IT power density, in watts per square foot (W/sqft)
# EUI = Energy Use Intensity, in kWh per square foot per year (kWh/sqft/yr)
#
# Depending on available inputs, demand is calculated via one of three paths:
#   1. Known IT MW:  MW_peak = IT_MW * PUE;  MWh_annual = MW_peak * 8760 * LF
#   2. Area + W/sqft: IT_MW = (A * D_w) / 1e6; then same as path 1
#   3. Area + EUI:   MWh_annual = (A * EUI) / 1000; MW_peak = MWh_annual / (8760 * LF)
# dataset variables.
EGRID_FILE = "egrid2023_data_rev2.xlsx"
EGRID_YEAR_SUFFIX = "23"
EIA860_PLANT_FILE = "2___Plant_Y2024.xlsx"
EIA860_GEN_FILE = "3_1_Generator_Y2024.xlsx"

# eGRID columns.
EG_SR = {"subregion": "SUBRGN", "name": "SRNAME",
         "net_gen_mwh": "SRNGENAN", "capacity_mw": "SRNAMEPCAP",
         "co2_lb_mwh": "SRCO2RTA", "co2e_lb_mwh": "SRC2ERTA",
         "nox_lb_mwh": "SRNOXRTA", "so2_lb_mwh": "SRSO2RTA"}

EG_PL = {"plant_id": "ORISPL", "name": "PNAME", "lat": "LAT", "lon": "LON", "subregion": "SUBRGN"}

# EIA860 column names.
E860_PLANT = {"plant_id": "Plant Code", "name": "Plant Name", "state": "State",
              "lat": "Latitude", "lon": "Longitude",
              "ba": "Balancing Authority Code"}
# convert metric tons to kilotons (thousands of metric tons) for cleaner x-axis labels
E860_GEN = {"plant_id": "Plant Code", "capacity_mw": "Nameplate Capacity (MW)", "technology": "Technology", "fuel": "Energy Source 1"}

# Electricity in kWh per square foot per year.
EUI_KWH_PER_SQFT = {"commercial_average": 12.6,}

HOURS_PER_YEAR = 8760
LB_PER_METRIC_TON = 2204.62
LB_PER_SHORT_TON = 2000.0


# Each row describes one eGRID region. Keep its pollution rates in lb/MWh,
# annual generation in MWh, and generating capacity in MW. The region code
# becomes the index so both impact calculations can look up the same row.
def load_egrid_subregions(path=EGRID_FILE, suffix=EGRID_YEAR_SUFFIX):
# cleanest (lo) and dirtiest (hi) subregions for quick inspection
    df = pd.read_excel(path, sheet_name=f"SRL{suffix}", header=1)
    df = df[list(EG_SR.values())].rename(columns={v: k for k, v in EG_SR.items()})
    
    return df.set_index("subregion")


# Each plant needs coordinates and a region code for the nearest-plant lookup.
# Drop rows missing any of those three fields. The remaining points give
# find_subregion() a fallback when no region polygon contains the site.
def load_egrid_plants(path=EGRID_FILE, suffix=EGRID_YEAR_SUFFIX):
    
    df = pd.read_excel(path, sheet_name=f"PLNT{suffix}", header=1)
    df = df[list(EG_PL.values())].rename(columns={v: k for k, v in EG_PL.items()})
    
    return df.dropna(subset=["lat", "lon", "subregion"])


# Several generators can belong to one plant. Add their MW by plant,
# technology and fuel, then attach the plant coordinates to each group.
# Those rows let calculate_grid_burden() total the capacity near a site.
def load_eia860(plant_path=EIA860_PLANT_FILE, gen_path=EIA860_GEN_FILE):
    
    plants = pd.read_excel(plant_path, sheet_name="Plant", header=1)
    plants = plants[list(E860_PLANT.values())].rename(
        columns={v: k for k, v in E860_PLANT.items()})

    gens = pd.read_excel(gen_path, sheet_name="Operable", header=1)
    gens = gens[list(E860_GEN.values())].rename(
        columns={v: k for k, v in E860_GEN.items()})
    
    gens["capacity_mw"] = pd.to_numeric(gens["capacity_mw"], errors="coerce")

    cap = (gens.groupby(["plant_id", "technology", "fuel"], dropna=False)
               ["capacity_mw"].sum().reset_index())
    
    out = cap.merge(plants, on="plant_id", how="left", validate="many_to_one")
    
    out["lat"] = pd.to_numeric(out["lat"], errors="coerce")
    out["lon"] = pd.to_numeric(out["lon"], errors="coerce")
    
    return out.dropna(subset=["lat", "lon"])


# Start with one site and two Series holding the plant latitudes and longitudes.
# The haversine formula measures the distance along the Earth's surface.
# It gives one distance in km per plant, keeping the index for later lookups.
def haversine_km(lat1, lon1, lat2, lon2):
    #R = 6371.0 (Earth's mean radius in km) and the central angle formula 2 * asin(sqrt(a))
    r = 6371.0
    lat1, lon1 = math.radians(lat1), math.radians(lon1)
    lat2 = lat2.apply(math.radians) if hasattr(lat2, "apply") else math.radians(lat2)
    lon2 = lon2.apply(math.radians) if hasattr(lon2, "apply") else math.radians(lon2)
    
    dlat, dlon = lat2 - lat1, lon2 - lon1
    
    a = ((dlat / 2).apply(math.sin) ** 2
         + math.cos(lat1) * lat2.apply(math.cos) * (dlon / 2).apply(math.sin) ** 2)
    
    return 2 * r * a.apply(lambda x: math.asin(math.sqrt(x)))


# First look for a region polygon containing the site point. If that search
# misses or no map was supplied, use the region of the closest eGRID plant.
# Return the region code and lookup method so the approximation stays visible.
def find_subregion(lat, lon, egrid_plants=None, shapefile=None):
    
    if shapefile:
        
        regions = gpd.read_file(shapefile).to_crs("EPSG:4326")
        hit = regions[regions.contains(Point(lon, lat))]
        
        if len(hit):
            col = "SUBRGN" if "SUBRGN" in hit.columns else hit.columns[0]
            
            return hit.iloc[0][col], "shapefile"
    
    d = haversine_km(lat, lon, egrid_plants["lat"], egrid_plants["lon"])
    
    return egrid_plants.loc[d.idxmin(), "subregion"], "nearest_plant (approximate)"


# With IT MW or floor area × power density, PUE gives peak facility MW.
# Annual MWh = peak MW × 8,760 × load factor. With only floor area,
# annual kWh per square foot gives energy first, then peak MW is inferred.
# Both paths return the two quantities used for the grid comparison.
def estimate_demand(mw=None, sqft=None, building_type="commercial_average",
                    eui_kwh_per_sqft=None, w_per_sqft=None,
                    load_factor=1.0, pue=1.0):
    
    if mw is not None:
        peak_mw = mw * pue
        annual_mwh = peak_mw * HOURS_PER_YEAR * load_factor
        method = f"known MW ({mw} MW, PUE {pue}, load factor {load_factor})"
    
    elif sqft is not None and w_per_sqft is not None:
        peak_mw = sqft * w_per_sqft / 1e6 * pue
        annual_mwh = peak_mw * HOURS_PER_YEAR * load_factor
        method = (f"square footage x power density ({w_per_sqft} W/sqft, "
                  f"PUE {pue}, load factor {load_factor})")
    
    elif sqft is not None:
        
        eui = eui_kwh_per_sqft or EUI_KWH_PER_SQFT.get(building_type)
        
        annual_mwh = sqft * eui / 1000
        peak_mw = annual_mwh / HOURS_PER_YEAR / load_factor
        method = f"square footage x EUI ({eui} kWh/sqft/yr, load factor {load_factor})"
    
    return {"peak_mw": peak_mw, "annual_mwh": annual_mwh, "demand_method": method}

# estimate_emissions()
#
# MWh_consumed = electricity delivered to the facility meter, in MWh/yr
# L_grid = regional grid gross loss fraction (power lost in transmission/distribution)
# MWh_generated = total electricity power plants must generate to cover meter load + line losses:
#                 MWh_consumed / (1 - L_grid)
# R_co2, R_co2e = regional emission factors for pure CO2 and CO2-equivalent (lb/MWh)
# R_nox, R_so2 = regional emission factors for nitrogen oxides and sulfur dioxide (lb/MWh)
# 2204.62262 = conversion factor from pounds (lb) to metric tons (1 metric ton = 2,204.62 lb)


# Start with the annual MWh delivered to the facility. At 5% grid loss,
# the grid must generate delivered MWh / 0.95. Multiply generated MWh by
# each regional rate in lb/MWh, then convert the carbon totals to tons.
def estimate_emissions(annual_mwh, subregion, egrid_sr, grid_loss_pct=0.0):
    
    sr = egrid_sr.loc[subregion]
    mwh_generated = annual_mwh / (1 - grid_loss_pct / 100)
    co2_lb = mwh_generated * sr["co2_lb_mwh"]
    co2e_lb = mwh_generated * sr["co2e_lb_mwh"]
    
    return {
        "subregion": subregion,
        "subregion_name": sr["name"],
        "co2_rate_lb_per_mwh": sr["co2_lb_mwh"],
        "mwh_incl_losses": mwh_generated,
        "co2_metric_tons": co2_lb / LB_PER_METRIC_TON,
        "co2_short_tons": co2_lb / LB_PER_SHORT_TON,
        "co2e_metric_tons": co2e_lb / LB_PER_METRIC_TON,
        "nox_lb": mwh_generated * sr["nox_lb_mwh"],
        "so2_lb": mwh_generated * sr["so2_lb_mwh"],
    }

# calculate_grid_burden()
#
# d_km = great-circle (Haversine) distance from the facility to each power plant, in km
# R_search = search radius around the facility for local grid analysis (default = 50 km)
# Cap_local = sum of nameplate capacity (MW) of all operable generators within R_search
# Cap_subregion = total nameplate capacity (MW) across the entire eGRID subregion
# Gen_subregion = total annual net electricity generation (MWh) across the subregion
# Burden_pct = facility demand expressed as a % of local/regional capacity or generation


# Compare annual MWh with regional generation and peak MW with capacity.
# For the local share, the denominator is the summed plant capacity inside
# the radius. A zero denominator leaves that percentage unknown. Nearby
# capacity describes the area and does not identify the facility's supplier.
def calculate_grid_burden(peak_mw, annual_mwh, lat, lon, subregion, egrid_sr, eia860, radius_km=50):
    
    sr = egrid_sr.loc[subregion]

    d = haversine_km(lat, lon, eia860["lat"], eia860["lon"])
    
    nearby = eia860.loc[d <= radius_km].copy()
    
    local_cap = nearby["capacity_mw"].sum()
    local_mix = (nearby.groupby("technology")["capacity_mw"].sum().sort_values(ascending=False))

    return {
        "pct_of_subregion_generation": 100 * annual_mwh / sr["net_gen_mwh"],
        "pct_of_subregion_capacity": 100 * peak_mw / sr["capacity_mw"],
        "local_radius_km": radius_km,
        "local_plants": nearby["plant_id"].nunique(),
        "local_capacity_mw": local_cap,
        "pct_of_local_capacity": (100 * peak_mw / local_cap) if local_cap else float("nan"),
        "local_capacity_mix_mw": local_mix.round(1).to_dict(),
    }


# Demand tells us how much electricity to account for. The location picks
# the regional rates. Pass annual MWh to emissions and both demand values
# to grid burden, then collect their results under the same facility name.
def analyze_facility(name, lat, lon, egrid_sr, egrid_plants, eia860, shapefile=None, grid_loss_pct=0.0, radius_km=50, **demand_kwargs):
    
    demand = estimate_demand(**demand_kwargs)
    subregion, lookup = find_subregion(lat, lon, egrid_plants, shapefile)
    emissions = estimate_emissions(demand["annual_mwh"], subregion, egrid_sr, grid_loss_pct)
    burden = calculate_grid_burden(demand["peak_mw"], demand["annual_mwh"], lat, lon, subregion, egrid_sr, eia860, radius_km)
    
    return {"facility": name, "lat": lat, "lon": lon, "subregion_lookup": lookup, **demand, **emissions, **burden}
