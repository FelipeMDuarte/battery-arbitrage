"""The exercise's rules, checked on both optimisers: PuLP and dynamic programming."""

import pandas as pd
import pytest

from battery_arbitrage import Battery, optimise, optimise_dp, profit_per_period
from helpers import bought_mw, make_prices, sold_mw, stored_from_trades

both_solvers = pytest.mark.parametrize("solve", [optimise, optimise_dp])


def test_selling_5_mw_for_half_an_hour_at_50_pays_125():
    battery = Battery(capacity_mwh=5, max_charge_mw=5, max_discharge_mw=5)
    prices = make_prices([50, 0], [0])
    columns = ["buy_market1_mw", "sell_market1_mw", "buy_market2_mw", "sell_market2_mw"]
    schedule = pd.DataFrame(0.0, index=prices.index, columns=columns)
    schedule.loc[prices.index[0], "sell_market1_mw"] = 5

    assert profit_per_period(schedule, prices, battery).sum() == pytest.approx(125)

    next_day_prices = prices.set_axis(prices.index + pd.Timedelta(days=1))
    with pytest.raises(ValueError, match="same timestamps"):
        profit_per_period(schedule, next_day_prices, battery)


@both_solvers
def test_buys_cheap_and_sells_expensive_but_not_at_the_same_time(solve):
    # In the first hour, buying in Market 1 at 10 and selling in Market 2 at 100 would
    # make money without storing any energy, which is not allowed. The battery has
    # to charge in the first hour and sell in the second.
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)
    prices = make_prices([10, 10, 100, 100], [100, 50])

    schedule = solve(battery, prices)

    assert not ((bought_mw(schedule) > 0) & (sold_mw(schedule) > 0)).any()
    assert schedule["profit_gbp"].sum() == pytest.approx(100 - 10)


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
def test_limits_and_losses_are_not_swapped(solve):
    # Charges at up to 2 MW and stores 80% of what it buys: filling 1 MWh takes
    # 1.25 MWh bought (£12.50). Discharges at up to 1 MW and delivers 50% of what it
    # takes out: emptying it sells 0.5 MWh (£50). Swapping the limits or the losses
    # changes the profit.
    battery = Battery(
        capacity_mwh=1,
        max_charge_mw=2,
        max_discharge_mw=1,
        charge_efficiency=0.8,
        discharge_efficiency=0.5,
    )
    prices = make_prices([10, 10, 100, 100], [10, 100])

    schedule = solve(battery, prices)

    assert schedule["stored_mwh"].max() == pytest.approx(1)
    assert (sold_mw(schedule) <= 1 + 1e-6).all()
    assert schedule["profit_gbp"].sum() == pytest.approx(50 - 12.5)


@both_solvers
def test_trades_only_when_the_spread_pays_for_the_wear(solve):
    # A full cycle of this 1 MWh battery costs £30, so a £20 spread isn't worth it.
    battery = Battery(
        capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1, cycle_cost_gbp=30
    )

    small_spread = solve(battery, make_prices([10, 10, 30, 30], [10, 30]))
    large_spread = solve(battery, make_prices([10, 10, 100, 100], [10, 100]))

    assert small_spread["profit_gbp"].sum() == pytest.approx(0)
    assert large_spread["wear_gbp"].sum() == pytest.approx(30)
    assert large_spread["profit_gbp"].sum() == pytest.approx(100 - 10 - 30)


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
