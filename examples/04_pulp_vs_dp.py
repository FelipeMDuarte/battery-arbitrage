"""Compares PuLP with dynamic programming on all three years (about 4 minutes)."""

import time
from dataclasses import replace

from battery_arbitrage import load_battery, load_prices, optimise, optimise_dp

# £40 a cycle uses up the 5,000-cycle life in about 10 years (see the README).
battery = replace(load_battery("data/battery_parameters.csv"), cycle_cost_gbp=40)
prices = load_prices("data/market_prices.csv")

runs = {
    "PuLP, 30-day windows": lambda: optimise(battery, prices),
    "DP, 0.1 MWh grid": lambda: optimise_dp(battery, prices, step_mwh=0.1),
    "DP, 0.05 MWh grid": lambda: optimise_dp(battery, prices, step_mwh=0.05),
}

results = {}
for name, run in runs.items():
    start = time.perf_counter()
    profit = run()["profit_gbp"].sum()
    results[name] = (profit, time.perf_counter() - start)

pulp_profit = results["PuLP, 30-day windows"][0]
for name, (profit, seconds) in results.items():
    print(f"{name:24}  £{profit:>9,.0f}  {profit / pulp_profit:7.2%}  {seconds:6.1f}s")
