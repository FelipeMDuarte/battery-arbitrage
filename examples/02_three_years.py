"""Optimises all three years (about 25 seconds) and shows cash and cycles by year."""

from dataclasses import replace

from battery_arbitrage import load_battery, load_prices, optimise
from battery_arbitrage.prices import HOURS_PER_PERIOD
from battery_arbitrage.schedule import discharged_mwh

# £40 a cycle uses up the 5,000-cycle life in about 10 years (see the README).
battery = replace(load_battery("data/battery_parameters.csv"), cycle_cost_gbp=40)
prices = load_prices("data/market_prices.csv")

schedule = optimise(battery, prices)

for market in ["market1", "market2"]:
    net_sold_mw = schedule[f"sell_{market}_mw"] - schedule[f"buy_{market}_mw"]
    schedule[f"{market}_gbp"] = net_sold_mw * schedule[market] * HOURS_PER_PERIOD
schedule["cash_gbp"] = schedule["market1_gbp"] + schedule["market2_gbp"]
schedule["cycles"] = discharged_mwh(schedule, battery) / battery.capacity_mwh

by_year = schedule.groupby(schedule.index.year)[
    ["market1_gbp", "market2_gbp", "cash_gbp", "cycles"]
].sum()
print(by_year.round(0))

years = len(schedule) * HOURS_PER_PERIOD / (365.25 * 24)
cash = schedule["cash_gbp"].sum()
print(f"\nCash from trading: £{cash:,.0f} (£{cash / years:,.0f} a year)")
print(f"Cycles a year: {schedule['cycles'].sum() / years:.0f}")
