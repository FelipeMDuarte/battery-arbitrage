import pandas as pd

from battery_arbitrage.prices import HOURS_PER_PERIOD


def make_prices(market1, market2_hourly):
    """market1 has one price per half hour; market2_hourly has one price per hour."""
    index = pd.date_range("2026-01-01", periods=len(market1), freq="30min")
    market2 = [price for price in market2_hourly for _ in range(2)]
    return pd.DataFrame({"market1": market1, "market2": market2}, index=index)


def bought_mw(schedule):
    return schedule["buy_market1_mw"] + schedule["buy_market2_mw"]


def sold_mw(schedule):
    return schedule["sell_market1_mw"] + schedule["sell_market2_mw"]


def stored_from_trades(schedule, battery):
    """Stored energy at the end of each half hour, worked out only from the trades."""
    energy_in = bought_mw(schedule) * HOURS_PER_PERIOD * battery.charge_efficiency
    energy_out = sold_mw(schedule) * HOURS_PER_PERIOD / battery.discharge_efficiency
    return (energy_in - energy_out).cumsum()
