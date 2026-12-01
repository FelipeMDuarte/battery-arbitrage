"""Reading and checking the input data."""

import io

import pandas as pd
import pytest

from battery_arbitrage import (
    Battery,
    load_battery,
    load_prices,
    optimise,
    optimise_dp,
    profit_per_period,
)
from helpers import make_prices

both_solvers = pytest.mark.parametrize("solve", [optimise, optimise_dp])


def test_project_data_files_load():
    load_battery("data/battery_parameters.csv")
    load_prices("data/market_prices.csv")


def test_battery_file_losses_become_efficiencies():
    file = io.StringIO(
        "parameter,value,unit,description\n"
        "Max charging rate,3,MW,\n"
        "Max discharging rate,2,MW,\n"
        "Max storage volume,6,MWh,\n"
        "Battery charging efficiency,0.1,-,energy lost when charging\n"
        "Battery discharging efficiency,0.2,-,energy lost when discharging\n"
        "Capex,500000,£,\n"
    )

    assert load_battery(file) == Battery(
        capacity_mwh=6,
        max_charge_mw=3,
        max_discharge_mw=2,
        charge_efficiency=0.9,
        discharge_efficiency=0.8,
    )


@pytest.mark.parametrize(
    "field, value",
    [
        ("capacity_mwh", 0),
        ("max_charge_mw", -1),
        ("charge_efficiency", 0),
        ("discharge_efficiency", 1.2),
    ],
)
def test_rejects_impossible_battery(field, value):
    params = {
        "capacity_mwh": 4,
        "max_charge_mw": 2,
        "max_discharge_mw": 2,
        field: value,
    }

    with pytest.raises(ValueError):
        Battery(**params)


def test_price_file_keeps_only_the_two_markets_and_fills_market2():
    file = io.StringIO(
        "timestamp,market1,market2,notes\n"
        "2026-01-01 00:00,10,20,a\n"
        "2026-01-01 00:30,11,,b\n"
    )

    prices = load_prices(file)

    assert list(prices.columns) == ["market1", "market2"]
    assert prices["market2"].to_list() == [20, 20]


def test_price_file_with_a_gap_is_rejected():
    file = io.StringIO(
        "timestamp,market1,market2\n"
        "2026-01-01 00:00,10,20\n"
        "2026-01-01 00:30,11,\n"
        "2026-01-01 02:00,12,21\n"
        "2026-01-01 02:30,13,\n"
    )

    with pytest.raises(ValueError, match="no gaps"):
        load_prices(file)


@pytest.mark.parametrize(
    "hourly_price, half_hour_price, error",
    [(20, 25, "same price"), ("", 20, "missing")],
)
def test_price_file_rejects_missing_or_inconsistent_market2_price(
    hourly_price, half_hour_price, error
):
    # The previous hour has a price on both rows: a price missing at 01:00 must not
    # be copied from 00:30, which belongs to another hour.
    file = io.StringIO(
        "timestamp,market1,market2\n"
        "2026-01-01 00:00,10,20\n"
        "2026-01-01 00:30,11,20\n"
        f"2026-01-01 01:00,12,{hourly_price}\n"
        f"2026-01-01 01:30,13,{half_hour_price}\n"
    )

    with pytest.raises(ValueError, match=error):
        load_prices(file)


@both_solvers
def test_dispatch_rejects_prices_starting_at_half_past(solve):
    prices = make_prices([10, 20], [15])
    prices.index += pd.Timedelta(minutes=30)

    with pytest.raises(ValueError, match="on the hour"):
        solve(Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1), prices)


@both_solvers
def test_dispatch_rejects_different_market2_prices_within_an_hour(solve):
    prices = make_prices([10, 20], [15])
    prices.loc[prices.index[1], "market2"] = 16

    with pytest.raises(ValueError, match="same price"):
        solve(Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1), prices)


def test_profit_needs_schedule_and_prices_on_the_same_hours():
    prices = make_prices([10, 20], [15])
    schedule = optimise(
        Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1), prices
    )
    next_day_prices = prices.set_axis(prices.index + pd.Timedelta(days=1))

    with pytest.raises(ValueError, match="same timestamps"):
        profit_per_period(schedule, next_day_prices)
