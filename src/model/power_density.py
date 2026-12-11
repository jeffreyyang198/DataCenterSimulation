"""Compatibility imports for power density calibration."""

if __package__:
    from .energy.power_density import (
        ROOT,
        CALIBRATION_FILE,
        DENSITY_TOLERANCE,
        calculate_observed_power_density,
        load_power_density_calibration,
        summarize_power_density,
        estimate_rated_power_from_im3,
        assign_power_density_scenario,
    )
else:
    from energy.power_density import (
        ROOT,
        CALIBRATION_FILE,
        DENSITY_TOLERANCE,
        calculate_observed_power_density,
        load_power_density_calibration,
        summarize_power_density,
        estimate_rated_power_from_im3,
        assign_power_density_scenario,
    )
