"""The table both optimisers return: prices, trades, wear and profit per half hour."""

import pandas as pd

from .battery import Battery
from .prices import HOURS_PER_PERIOD

# Values this small are rounding noise, like -0.0000001 MW.
ROUNDING_NOISE = 1e-6


def build_schedule(
    prices: pd.DataFrame, dispatch: pd.DataFrame, battery: Battery
) -> pd.DataFrame:
    dispatch = dispatch.mask(dispatch.abs() < ROUNDING_NOISE, 0.0)
    schedule = pd.concat([prices[["market1", "market2"]], dispatch], axis=1)
    schedule["wear_gbp"] = wear_per_period(schedule, battery)
    schedule["profit_gbp"] = profit_per_period(schedule, prices, battery)
    return schedule


def discharged_mwh(schedule: pd.DataFrame, battery: Battery) -> pd.Series:
    """Energy taken out of storage in each half hour, before discharge losses."""
    sold_mw = schedule["sell_market1_mw"] + schedule["sell_market2_mw"]
    return sold_mw * HOURS_PER_PERIOD / battery.discharge_efficiency


def wear_per_period(schedule: pd.DataFrame, battery: Battery) -> pd.Series:
    return discharged_mwh(schedule, battery) * battery.wear_gbp_per_mwh


def profit_per_period(
    schedule: pd.DataFrame, prices: pd.DataFrame, battery: Battery
) -> pd.Series:
    """Cash from trading at the given prices, minus wear, for each half hour.

    The prices don't have to be the ones used to optimise: a plan made from a
    forecast can be valued at the prices that actually happened.
    """
    if not schedule.index.equals(prices.index):
        raise ValueError("the schedule and the prices must cover the same timestamps")

    net_market1_mw = schedule["sell_market1_mw"] - schedule["buy_market1_mw"]
    net_market2_mw = schedule["sell_market2_mw"] - schedule["buy_market2_mw"]
    market1_cash_rate = net_market1_mw * prices["market1"]
    market2_cash_rate = net_market2_mw * prices["market2"]
    cash = (market1_cash_rate + market2_cash_rate) * HOURS_PER_PERIOD
    return cash - wear_per_period(schedule, battery)
