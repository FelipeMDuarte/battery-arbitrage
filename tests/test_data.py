"""Reading and checking the input data."""

import dataclasses
import io
from numbers import Real

import pandas as pd
import pytest

from battery_arbitrage import Battery, load_battery, load_prices, optimise, optimise_dp
from helpers import make_prices

BATTERY_PARAMETERS_USED = [
    "Max charging rate",
    "Max discharging rate",
    "Max storage volume",
    "Battery charging efficiency",
    "Battery discharging efficiency",
    "Capex",
    "Lifetime (2)",
]


def test_battery_file_has_the_expected_structure():
    parameters = pd.read_csv("data/battery_parameters.csv", index_col="parameter")

    assert "value" in parameters.columns
    assert set(BATTERY_PARAMETERS_USED) <= set(parameters.index)
    assert pd.api.types.is_numeric_dtype(parameters["value"])

    battery = load_battery("data/battery_parameters.csv")
    assert isinstance(battery, Battery)
    assert all(isinstance(value, Real) for value in dataclasses.astuple(battery))


def test_price_file_has_the_expected_structure():
    prices = load_prices("data/market_prices.csv")

    assert isinstance(prices.index, pd.DatetimeIndex)
    assert prices.index.name == "timestamp"
    assert list(prices.columns) == ["market1", "market2"]
    assert all(pd.api.types.is_float_dtype(dtype) for dtype in prices.dtypes)
    assert not prices.empty


def test_spreadsheet_losses_become_efficiencies_and_capex_becomes_cycle_cost():
    # Made-up values, all different, so mixing up charge and discharge shows up.
    file = io.StringIO(
        "parameter,value\n"
        "Max charging rate,3\n"
        "Max discharging rate,2\n"
        "Max storage volume,6\n"
        "Battery charging efficiency,0.1\n"
        "Battery discharging efficiency,0.2\n"
        "Capex,200000\n"
        "Lifetime (2),4000\n"
    )

    assert load_battery(file) == Battery(
        capacity_mwh=6,
        max_charge_mw=3,
        max_discharge_mw=2,
        charge_efficiency=0.9,
        discharge_efficiency=0.8,
        cycle_cost_gbp=200_000 / 4_000,
    )


def test_price_file_keeps_only_the_two_markets_and_fills_market2():
    file = io.StringIO(
        "timestamp,market1,market2,notes\n"
        "2026-01-01 00:00,10,20,a\n"
        "2026-01-01 00:30,11,,b\n"
    )

    prices = load_prices(file)

    assert list(prices.columns) == ["market1", "market2"]
    assert prices["market2"].to_list() == [20, 20]


@pytest.mark.parametrize(
    "rows, error",
    [
        (["00:00,10,20", "00:30,11,", "02:00,12,21", "02:30,13,"], "no gaps"),
        (["00:30,10,20", "01:00,11,"], "on the hour"),
        (["00:00,10,20", "00:30,11,25"], "same price"),
        # A price missing at 01:00 must not be copied from 00:30, another hour.
        (["00:00,10,20", "00:30,11,20", "01:00,12,", "01:30,13,20"], "missing"),
    ],
)
def test_rejects_bad_price_file(rows, error):
    lines = ["timestamp,market1,market2"] + [f"2026-01-01 {row}" for row in rows]

    with pytest.raises(ValueError, match=error):
        load_prices(io.StringIO("\n".join(lines)))


def test_rejects_invalid_parameters():
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)
    prices = make_prices([10, 20], [15])

    with pytest.raises(ValueError, match="efficiencies"):
        Battery(
            capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1, charge_efficiency=0
        )
    with pytest.raises(ValueError, match="days_per_window"):
        optimise(battery, prices, days_per_window=0)
    with pytest.raises(ValueError, match="step_mwh"):
        optimise_dp(battery, prices, step_mwh=0)
