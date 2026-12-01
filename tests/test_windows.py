"""The day windows of the PuLP optimiser."""

import pytest

from battery_arbitrage import Battery, optimise
from helpers import make_prices, sold_mw


def test_energy_left_at_the_end_of_a_window_is_used_in_the_next():
    # Day 1 ends with a negative price: the battery is paid to charge and has no time to
    # sell before the window ends. Day 2 starts expensive and it sells what is left.
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)
    day1_market1 = [50] * 46 + [-50, -50]
    day2_market1 = [100, 100] + [50] * 46
    market2 = [50] * 23 + [-50] + [100] + [50] * 23
    prices = make_prices(day1_market1 + day2_market1, market2)

    schedule = optimise(battery, prices, days_per_window=1)

    assert schedule["stored_mwh"].iloc[47] == pytest.approx(1)
    assert sold_mw(schedule).iloc[48:50].to_list() == pytest.approx([1, 1])
    assert schedule["profit_gbp"].sum() == pytest.approx(50 + 100)


def test_short_windows_can_miss_a_trade_across_days():
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)
    prices = make_prices([50] * 46 + [1, 1, 100, 100] + [50] * 46, [50] * 48)

    two_days = optimise(battery, prices, days_per_window=2)
    day_by_day = optimise(battery, prices, days_per_window=1)

    assert two_days["stored_mwh"].iloc[47] == pytest.approx(1)
    assert two_days["profit_gbp"].sum() == pytest.approx(99)
    assert day_by_day["profit_gbp"].sum() == pytest.approx(0)


@pytest.mark.parametrize("days_per_window", [0, -1, 1.5, True])
def test_rejects_invalid_window_size(days_per_window):
    battery = Battery(capacity_mwh=1, max_charge_mw=1, max_discharge_mw=1)

    with pytest.raises(ValueError, match="days_per_window"):
        optimise(battery, make_prices([10, 20], [15]), days_per_window)
