"""The exercise's rules, checked on both optimisers: PuLP and dynamic programming."""

import pandas as pd
import pytest

from battery_arbitrage import Battery, optimise, optimise_dp, profit_per_period
from helpers import bought_mw, make_prices, sold_mw, stored_from_trades

both_solvers = pytest.mark.parametrize("solve", [optimise, optimise_dp])


def test_selling_5_mw_for_half_an_hour_at_50_pays_125():
    prices = make_prices([50, 0], [0])
    columns = ["buy_market1_mw", "sell_market1_mw", "buy_market2_mw", "sell_market2_mw"]
    schedule = pd.DataFrame(0.0, index=prices.index, columns=columns)
    schedule.loc[prices.index[0], "sell_market1_mw"] = 5

    assert profit_per_period(schedule, prices).sum() == pytest.approx(125)


@both_solvers
def test_buys_cheap_and_sells_expensive(solve):
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)
    prices = make_prices([10, 10, 100, 100], [10, 50])

    assert solve(battery, prices)["profit_gbp"].sum() == pytest.approx(100 - 10)


@both_solvers
def test_does_not_buy_and_sell_at_the_same_time(solve):
    # Buying in Market 1 at 10 and selling in Market 2 at 100 in the same hour would
    # make money without storing any energy, which is not allowed.
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)
    prices = make_prices([10, 10], [100])

    schedule = solve(battery, prices)

    assert not ((bought_mw(schedule) > 0) & (sold_mw(schedule) > 0)).any()
    assert schedule["profit_gbp"].sum() == pytest.approx(0)


@both_solvers
def test_power_is_split_between_markets_without_passing_the_limit(solve):
    # Selling 3 MW in Market 2 for the hour and 2 MW in Market 1 in the first half hour
    # uses all 5 MW of power and all 4 MWh stored: 2 × 0.5 × 100 + 3 × 1 × 60 = 280.
    battery = Battery(capacity_mwh=4, max_charge_mw=5, max_discharge_mw=5)
    prices = make_prices([0, 0, 100, 0], [0, 60])

    schedule = solve(battery, prices)
    selling_hour = schedule.iloc[2:]

    assert selling_hour["sell_market1_mw"].to_list() == pytest.approx([2, 0])
    assert selling_hour["sell_market2_mw"].to_list() == pytest.approx([3, 3])
    assert sold_mw(selling_hour).to_list() == pytest.approx([5, 3])
    assert schedule["profit_gbp"].sum() == pytest.approx(280)


@both_solvers
def test_charge_and_discharge_limits_are_not_swapped(solve):
    # Charges at up to 2 MW and discharges at up to 1 MW: it buys 2 MWh in one hour
    # and takes two hours to sell it all.
    battery = Battery(capacity_mwh=10, max_charge_mw=2, max_discharge_mw=1)
    prices = make_prices([10, 10, 100, 100, 100, 100], [10, 100, 100])

    schedule = solve(battery, prices)

    assert bought_mw(schedule).to_list() == pytest.approx([2, 2, 0, 0, 0, 0])
    assert sold_mw(schedule).to_list() == pytest.approx([0, 0, 1, 1, 1, 1])
    assert schedule["profit_gbp"].sum() == pytest.approx(2 * 100 - 2 * 10)


@both_solvers
def test_charge_and_discharge_losses_are_not_swapped(solve):
    # 80% of what is bought is stored and 50% of what is taken out reaches the grid.
    # Filling 1 MWh needs 1.25 MWh bought (£12.50); emptying it sells 0.5 MWh (£50).
    battery = Battery(
        capacity_mwh=1,
        max_charge_mw=10,
        max_discharge_mw=10,
        charge_efficiency=0.8,
        discharge_efficiency=0.5,
    )
    prices = make_prices([10, 10, 100, 100], [10, 100])

    schedule = solve(battery, prices)

    assert schedule["stored_mwh"].max() == pytest.approx(1)
    assert schedule["profit_gbp"].sum() == pytest.approx(50 - 12.5)


@both_solvers
def test_follows_every_rule_on_real_prices(solve, first_week):
    battery = Battery(
        capacity_mwh=4,
        max_charge_mw=2,
        max_discharge_mw=1.5,
        charge_efficiency=0.8,
        discharge_efficiency=0.9,
    )

    schedule = solve(battery, first_week)

    assert not ((bought_mw(schedule) > 0) & (sold_mw(schedule) > 0)).any()
    assert (bought_mw(schedule) <= 2 + 1e-6).all()
    assert (sold_mw(schedule) <= 1.5 + 1e-6).all()
    assert schedule["stored_mwh"].between(0, 4).all()
    expected_stored = stored_from_trades(schedule, battery)
    assert schedule["stored_mwh"].to_list() == pytest.approx(
        expected_stored.to_list(), abs=1e-4
    )
    for column in ["buy_market2_mw", "sell_market2_mw"]:
        assert (
            schedule[column].iloc[0::2].to_list()
            == schedule[column].iloc[1::2].to_list()
        )
