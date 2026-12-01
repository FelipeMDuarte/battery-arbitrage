"""The table both optimisers return: prices, trades and profit per half hour."""

import pandas as pd

from .prices import HOURS_PER_PERIOD

# Values this small are rounding noise, like -0.0000001 MW.
ROUNDING_NOISE = 1e-6


def build_schedule(prices: pd.DataFrame, dispatch: pd.DataFrame) -> pd.DataFrame:
    dispatch = dispatch.mask(dispatch.abs() < ROUNDING_NOISE, 0.0)
    schedule = pd.concat([prices[["market1", "market2"]], dispatch], axis=1)
    schedule["profit_gbp"] = profit_per_period(schedule, prices)
    return schedule


def profit_per_period(schedule: pd.DataFrame, prices: pd.DataFrame) -> pd.Series:
    """Profit of each half hour of the schedule at the given prices.

    The prices don't have to be the ones used to optimise: a plan made from a
    forecast can be valued at the prices that actually happened.
    """
    if not schedule.index.equals(prices.index):
        raise ValueError("the schedule and the prices must cover the same timestamps")

    net_market1_mw = schedule["sell_market1_mw"] - schedule["buy_market1_mw"]
    net_market2_mw = schedule["sell_market2_mw"] - schedule["buy_market2_mw"]
    market1_cash_rate = net_market1_mw * prices["market1"]
    market2_cash_rate = net_market2_mw * prices["market2"]
    return (market1_cash_rate + market2_cash_rate) * HOURS_PER_PERIOD
