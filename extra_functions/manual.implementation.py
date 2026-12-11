import math

# Use this when the IT energy for a period is already known in MWh.
# PUE is total facility energy divided by IT energy. At a PUE of 1.2,
# every 1 MWh used by the servers takes 1.2 MWh at the facility meter.
# Both energy values cover the same period.
def estimate_facility_energy(it_energy_mwh, pue):

    if not math.isfinite(it_energy_mwh) or it_energy_mwh < 0:
        raise ValueError("IT energy can't be negative")

    if not math.isfinite(pue) or pue <1:

        raise ValueError("PUE has to be  1 or above")



    return it_energy_mwh * pue

facilityenergy= estimate_facility_energy(it_energy_mwh=10000, pue=1.2)


# The building example starts with the footprint IM3 measured in ft².
# Footprint × area factor estimates gross floor area. Multiplying that area
# by the assumed IT watts per ft² gives watts at full load. Divide by
# 1,000,000 to get rated IT power in MW, the input to estimate_avg_it_power().
def estimate_power_demand(im3_areasqft, effective_areafactor, power_density_perft2, site_type='building'):

    if site_type != 'building':
        raise ValueError("Power estimation only supports building footprints")

    if not math.isfinite(im3_areasqft) or im3_areasqft<= 0 :
        raise ValueError("IM3 area has to be a positive  number")
           
    if not math.isfinite(effective_areafactor) or effective_areafactor<=0:
        raise ValueError("Effective area factor has to be a positive  number")
    
    if not math.isfinite(power_density_perft2) or power_density_perft2<=0:
        raise ValueError("Power density has to be a positive  number")
    
    
    effective_area= (im3_areasqft*effective_areafactor)
    
    power_watts= (effective_area* power_density_perft2)
    
    return power_watts/1000000


# The simple load-factor calculation takes power in MW before utilization.
# Annual MWh = power_mw × utilization × 8,760. Giving it the average IT
# power from the idle calculation would count utilization twice.
# The sources for the assumed utilization and power density still need checking.
def estimate_annual_energy(power_mw, utilization):

    hours_year=8760

    if not math.isfinite(power_mw) or power_mw<0:

         raise ValueError("Power demand can't be negative")

    if not 0<= utilization <=1:

         raise ValueError("Utilization has to be between 0 and 1")

    return (power_mw*hours_year*utilization)


# In the building example, some of the rated power is drawn even at zero load.
# Idle MW = rated MW × idle_fraction. Utilization applies to the gap between
# idle and full load. With 2 MW idle and 10 MW rated, half load draws 6 MW.
# That average IT power is what estimate_annual_facility_energy() takes next.
def estimate_avg_it_power( ratedpower_mw, utilization, idle_fraction):

    if not math.isfinite(ratedpower_mw) or ratedpower_mw<0:
        raise ValueError("Rated power can't be negative")

    if not 0<= utilization<=1:
       raise ValueError("Utilization has to be between 0 and 1")

    if not 0<= idle_fraction <=1:
        raise ValueError("Idle fraction has to be between 0 and 1")

    idle_power=(ratedpower_mw*idle_fraction)

    avg_power_mw= ( idle_power + utilization*(ratedpower_mw-idle_power))
    
    return avg_power_mw

# The previous step gives average IT power in MW for the servers alone.
# Multiplying by PUE brings in cooling and the rest of the facility overhead.
# Annual facility MWh = average IT MW × PUE × 8,760 hours.
# This is the final electricity estimate in the building example below.
def estimate_annual_facility_energy(avg_it_powermw, pue):

    hour_year=8760

    if not math.isfinite(avg_it_powermw) or avg_it_powermw <0:
        raise ValueError("Avg IT power can't be negative")

    if not math.isfinite(pue) or pue<1:
        raise ValueError("PUE  must be at least 1")

    facility_powermw= (avg_it_powermw*pue)

    return(facility_powermw*hour_year)


rated_powermw= estimate_power_demand(im3_areasqft=250000, effective_areafactor=1.0, power_density_perft2=162.7)

avg_it_powermw= estimate_avg_it_power(ratedpower_mw=rated_powermw, utilization=0.80,idle_fraction=0.20)

annual_energymwh= estimate_annual_facility_energy(avg_it_powermw=avg_it_powermw, pue=1.40)

    
