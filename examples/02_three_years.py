"""Optimises all three years (about 2 minutes) and shows profit by year and market."""

from battery_arbitrage import load_battery, load_prices, optimise
from battery_arbitrage.prices import HOURS_PER_PERIOD

battery = load_battery("data/battery_parameters.csv")
prices = load_prices("data/market_prices.csv")

schedule = optimise(battery, prices)

for market in ["market1", "market2"]:
    net_sold_mw = schedule[f"sell_{market}_mw"] - schedule[f"buy_{market}_mw"]
    schedule[f"{market}_gbp"] = net_sold_mw * schedule[market] * HOURS_PER_PERIOD

by_year = schedule.groupby(schedule.index.year)[
    ["market1_gbp", "market2_gbp", "profit_gbp"]
].sum()
print(by_year.round(0))
print(f"\nGross arbitrage: £{schedule['profit_gbp'].sum():,.0f}")
