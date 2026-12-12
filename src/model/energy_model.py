"""Compatibility imports for the facility energy model."""

if __package__:
    from .energy.energy_model import (
        estimate_average_it_power,
        estimate_annual_facility_energy,
    )
else:
    from energy.energy_model import (
        estimate_average_it_power,
        estimate_annual_facility_energy,
    )
