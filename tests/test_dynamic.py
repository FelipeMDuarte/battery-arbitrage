"""Behaviour specific to the dynamic programming."""

import pytest

from battery_arbitrage import Battery, optimise, optimise_dp
from helpers import make_prices


@pytest.mark.parametrize("capacity", [0.03, 0.26, 0.2600009])
def test_uses_full_capacity_when_it_is_not_a_multiple_of_the_step(capacity):
    battery = Battery(capacity_mwh=capacity, max_charge_mw=1, max_discharge_mw=1)
    prices = make_prices([0, 0, 100, 100], [0, 100])

    schedule = optimise_dp(battery, prices, step_mwh=0.1)

    assert schedule["stored_mwh"].between(0, capacity).all()
    assert schedule["stored_mwh"].max() == pytest.approx(capacity)
    assert schedule["profit_gbp"].sum() == pytest.approx(capacity * 100)


def test_never_beats_the_solver_on_the_same_week(first_week):
    # The DP only sees a grid of energy levels, so over the same period it can't beat
    # the solver. The slack is there because HiGHS may stop within 0.01% of the optimum.
    battery = Battery(
        capacity_mwh=4,
        max_charge_mw=2,
        max_discharge_mw=2,
        charge_efficiency=0.8,
        discharge_efficiency=0.9,
    )

    solver_profit = optimise(battery, first_week)["profit_gbp"].sum()
    dp_profit = optimise_dp(battery, first_week)["profit_gbp"].sum()

    assert dp_profit <= solver_profit * 1.0001


@pytest.mark.parametrize("step_mwh", [0, -0.1, float("nan"), float("inf")])
def test_rejects_invalid_step(step_mwh):
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)

    with pytest.raises(ValueError, match="step_mwh"):
        optimise_dp(battery, make_prices([10, 20], [15]), step_mwh)
