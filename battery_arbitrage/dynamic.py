"""The same optimisation as optimizer.py, solved by dynamic programming, no solver.

The stored energy can only sit on a grid of levels: 0, 0.1, 0.2, ..., 4 MWh. Hour by
hour, we keep the best profit that ends the hour at each level and the path that got
there. At the end we start from the best final level and walk the paths back.

Each hour has two half hours, so one step goes from a start level, through a middle
level, to an end level. The power in each half hour comes from the change in level.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .battery import Battery
from .prices import HOURS_PER_PERIOD, PERIODS_PER_HOUR, validate_prices
from .schedule import build_schedule

EMPTY_LEVEL = 0
# Lets a change in level that needs exactly the maximum power pass the limit check.
LIMIT_TOLERANCE_MW = 1e-9


@dataclass
class _Grid:
    """The energy levels and every start -> middle -> end path one hour can take."""

    levels_mwh: np.ndarray
    # Power to move [from level, to level] in half an hour: + sells, - buys.
    power_mw: np.ndarray
    # The rest line up with [start level, middle level, end level].
    first_half_mw: np.ndarray
    second_half_mw: np.ndarray
    shared_mw: np.ndarray
    wear_gbp: np.ndarray
    impossible_path_penalty: np.ndarray  # 0, or -inf when a half hour breaks a limit


def optimise_dp(
    battery: Battery, prices: pd.DataFrame, step_mwh: float = 0.1
) -> pd.DataFrame:
    validate_prices(prices)
    _validate_step(step_mwh)

    grid = _build_grid(battery, step_mwh)
    best_path_by_level, best_end_level = _search_best_paths(grid, prices)
    path = _trace_path(best_path_by_level, best_end_level)
    return build_schedule(prices, _dispatch_from_path(grid, path, prices), battery)


def _validate_step(step_mwh: float) -> None:
    if not np.isfinite(step_mwh) or step_mwh <= 0:
        raise ValueError("step_mwh must be positive and finite")


def _build_grid(battery: Battery, step_mwh: float) -> _Grid:
    levels_mwh = _energy_levels(battery.capacity_mwh, step_mwh)
    power_mw, within_limits = _power_between_levels(battery, levels_mwh)
    first_half_mw = power_mw[:, :, None]
    second_half_mw = power_mw[None, :, :]
    both_halves_within_limits = within_limits[:, :, None] & within_limits[None, :, :]
    wear_gbp = _wear_between_levels(battery, levels_mwh)
    return _Grid(
        levels_mwh=levels_mwh,
        power_mw=power_mw,
        first_half_mw=first_half_mw,
        second_half_mw=second_half_mw,
        shared_mw=_shared_power(first_half_mw, second_half_mw),
        wear_gbp=wear_gbp[:, :, None] + wear_gbp[None, :, :],
        impossible_path_penalty=np.where(both_halves_within_limits, 0.0, -np.inf),
    )


def _energy_levels(capacity_mwh: float, step_mwh: float) -> np.ndarray:
    """0, one step, two steps... and the exact capacity, even if not a multiple."""
    levels = np.arange(0, capacity_mwh, step_mwh)
    return np.append(levels[levels < capacity_mwh], capacity_mwh)


def _power_between_levels(battery: Battery, levels_mwh: np.ndarray):
    """Power (MW, + sells, - buys) to move from one level to another in half an hour."""
    change_mwh = levels_mwh[None, :] - levels_mwh[:, None]
    into_battery_mw = change_mwh / HOURS_PER_PERIOD
    buy_mw = np.maximum(into_battery_mw, 0) / battery.charge_efficiency
    sell_mw = np.maximum(-into_battery_mw, 0) * battery.discharge_efficiency
    within_charge_limit = buy_mw <= battery.max_charge_mw + LIMIT_TOLERANCE_MW
    within_discharge_limit = sell_mw <= battery.max_discharge_mw + LIMIT_TOLERANCE_MW
    return sell_mw - buy_mw, within_charge_limit & within_discharge_limit


def _wear_between_levels(battery: Battery, levels_mwh: np.ndarray) -> np.ndarray:
    """Wear cost to move from one level to another: only discharging wears."""
    discharged_mwh = np.maximum(levels_mwh[:, None] - levels_mwh[None, :], 0)
    return discharged_mwh * battery.wear_gbp_per_mwh


def _shared_power(first_half_mw, second_half_mw):
    """The power both half hours have in common, which Market 2 can take for the hour.

    There is none unless both half hours trade in the same direction.
    """
    same_direction = first_half_mw * second_half_mw > 0
    shared_mw = np.minimum(abs(first_half_mw), abs(second_half_mw))
    return np.where(same_direction, np.sign(first_half_mw) * shared_mw, 0)


def _market2_premium_per_mw(price_market2, price_first, price_second):
    """How much more Market 2 pays than Market 1 for 1 MW sold over the whole hour.

    Negative when Market 2 is cheaper, which is what a buyer wants.
    """
    return 2 * price_market2 - price_first - price_second


def _market2_power(shared_mw, premium_per_mw):
    """The shared power goes to Market 2 only when that earns more than Market 1."""
    return np.where(shared_mw * premium_per_mw > 0, shared_mw, 0)


def _prices_by_hour(prices: pd.DataFrame) -> np.ndarray:
    """One row per hour: Market 1 first half, Market 1 second half, Market 2."""
    market1_prices = prices["market1"].to_numpy().reshape(-1, PERIODS_PER_HOUR)
    market2_prices = prices["market2"].to_numpy()[::PERIODS_PER_HOUR]
    return np.column_stack([market1_prices, market2_prices])


def _path_profit_for_hour(grid: _Grid, hour_prices: np.ndarray) -> np.ndarray:
    price_first, price_second, price_market2 = hour_prices
    market1_cash_rate = (
        price_first * grid.first_half_mw + price_second * grid.second_half_mw
    )
    premium_per_mw = _market2_premium_per_mw(price_market2, price_first, price_second)
    market2_extra_rate = _market2_power(grid.shared_mw, premium_per_mw) * premium_per_mw
    cash = HOURS_PER_PERIOD * (market1_cash_rate + market2_extra_rate)
    return cash - grid.wear_gbp + grid.impossible_path_penalty


def _search_best_paths(grid: _Grid, prices: pd.DataFrame):
    hour_prices = _prices_by_hour(prices)
    level_count = len(grid.levels_mwh)
    best_profit_by_level = np.full(level_count, -np.inf)
    best_profit_by_level[EMPTY_LEVEL] = 0.0
    best_path_by_level = np.empty((len(hour_prices), level_count), dtype=int)

    for hour, prices_this_hour in enumerate(hour_prices):
        path_profit = _path_profit_for_hour(grid, prices_this_hour)
        total_profit = best_profit_by_level[:, None, None] + path_profit
        # Each row joins a start level and a middle level; each column is an end level.
        profit_by_path = total_profit.reshape(-1, level_count)
        best_path_by_level[hour] = profit_by_path.argmax(axis=0)
        best_profit_by_level = profit_by_path.max(axis=0)

    return best_path_by_level, best_profit_by_level.argmax()


def _trace_path(best_path_by_level: np.ndarray, end_level: int) -> np.ndarray:
    """Walk back from the final level. One row per hour: start, middle and end level."""
    hour_count, level_count = best_path_by_level.shape
    path = np.empty((hour_count, 3), dtype=int)
    for hour in reversed(range(hour_count)):
        flat_path = best_path_by_level[hour, end_level]
        start_level, middle_level = divmod(flat_path, level_count)
        path[hour] = start_level, middle_level, end_level
        end_level = start_level
    return path


def _dispatch_from_path(
    grid: _Grid, path: np.ndarray, prices: pd.DataFrame
) -> pd.DataFrame:
    net_market1_mw, net_market2_mw = _net_power_by_market(grid, path, prices)
    middle_level, end_level = path[:, 1], path[:, 2]
    level_at_period_end = np.column_stack([middle_level, end_level]).ravel()

    return pd.DataFrame(
        {
            "buy_market1_mw": np.maximum(-net_market1_mw, 0),
            "sell_market1_mw": np.maximum(net_market1_mw, 0),
            "buy_market2_mw": np.maximum(-net_market2_mw, 0),
            "sell_market2_mw": np.maximum(net_market2_mw, 0),
            "stored_mwh": grid.levels_mwh[level_at_period_end],
        },
        index=prices.index,
    )


def _net_power_by_market(grid: _Grid, path: np.ndarray, prices: pd.DataFrame):
    """Net power (+ sells, - buys) in each market for every half hour of the path."""
    start_level, middle_level, end_level = path.T
    first_half_mw = grid.power_mw[start_level, middle_level]
    second_half_mw = grid.power_mw[middle_level, end_level]

    price_first, price_second, price_market2 = _prices_by_hour(prices).T
    premium_per_mw = _market2_premium_per_mw(price_market2, price_first, price_second)
    shared_mw = _shared_power(first_half_mw, second_half_mw)
    market2_hourly_mw = _market2_power(shared_mw, premium_per_mw)

    net_market2_mw = np.repeat(market2_hourly_mw, PERIODS_PER_HOUR)
    net_total_mw = np.column_stack([first_half_mw, second_half_mw]).ravel()
    return net_total_mw - net_market2_mw, net_market2_mw
