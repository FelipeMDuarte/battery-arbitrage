from dataclasses import dataclass

import pandas as pd


@dataclass
class Battery:
    capacity_mwh: float
    max_charge_mw: float
    max_discharge_mw: float
    charge_efficiency: float = 1.0
    discharge_efficiency: float = 1.0

    def __post_init__(self):
        if self.capacity_mwh <= 0:
            raise ValueError("capacity must be positive")
        if self.max_charge_mw < 0 or self.max_discharge_mw < 0:
            raise ValueError("maximum charge and discharge power can't be negative")
        for efficiency in (self.charge_efficiency, self.discharge_efficiency):
            if not 0 < efficiency <= 1:
                raise ValueError("efficiencies must be above 0 and at most 1")


def load_battery(file) -> Battery:
    parameters = pd.read_csv(file, index_col="parameter")["value"]

    # In the spreadsheet, "efficiency" is the share of energy lost (0.05), not kept.
    return Battery(
        capacity_mwh=parameters["Max storage volume"],
        max_charge_mw=parameters["Max charging rate"],
        max_discharge_mw=parameters["Max discharging rate"],
        charge_efficiency=1 - parameters["Battery charging efficiency"],
        discharge_efficiency=1 - parameters["Battery discharging efficiency"],
    )
