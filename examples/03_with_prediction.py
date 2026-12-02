"""Plans a period from a price forecast and values the plan at the real prices.

The forecast for each half hour is the average price of the same half hour over the
previous weeks_of_history weeks; with 1 it is simply last week's price. To use your
own model, produce a DataFrame in the same format.
"""

from dataclasses import replace

import pandas as pd

from battery_arbitrage import load_battery, load_prices, optimise, profit_per_period

# £40 a cycle uses up the 5,000-cycle life in about 10 years (see the README).
battery = replace(load_battery("data/battery_parameters.csv"), cycle_cost_gbp=40)
prices = load_prices("data/market_prices.csv")

# real_prices = prices.loc["2019-01":"2019-06"]   # first half of 2019
# real_prices = prices.loc["2019"]                # whole year
real_prices = prices.loc["2019-01"]

weeks_of_history = 4
past_weeks = [
    prices.shift(freq=pd.Timedelta(weeks=k)) for k in range(1, weeks_of_history + 1)
]
forecast = pd.concat(past_weeks).groupby(level=0).mean().loc[real_prices.index]

# Planning one day at a time, the forecast only uses prices that are already known.
# The benchmark uses the same windows, so the gap measures the forecast alone.
days_per_window = 1
plan = optimise(battery, forecast, days_per_window)

expected = plan["profit_gbp"].sum()
realised = profit_per_period(plan, real_prices, battery).sum()
benchmark = optimise(battery, real_prices, days_per_window)["profit_gbp"].sum()

print(f"Expected profit from the forecast:  £{expected:,.2f}")
print(f"Actual profit:                      £{realised:,.2f}")
print(f"Benchmark with the real prices:     £{benchmark:,.2f}")
print(f"The forecast plan earned {realised / benchmark:.0%} of the benchmark")
