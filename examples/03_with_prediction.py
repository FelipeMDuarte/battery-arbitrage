"""Plans a period from a price forecast and values the plan at the real prices.

The forecast for each half hour is the average price of the same half hour over the
previous weeks_of_history weeks; with 1 it is simply last week's price. To use your
own model, produce a DataFrame in the same format.
"""

import pandas as pd

from battery_arbitrage import load_battery, load_prices, optimise, profit_per_period

battery = load_battery("data/battery_parameters.csv")
prices = load_prices("data/market_prices.csv")

# real_prices = prices.loc["2019-01":"2019-06"]   # first half of 2019
# real_prices = prices.loc["2019"]                # whole year
real_prices = prices.loc["2019-01"]

weeks_of_history = 4
past_weeks = [
    prices.shift(freq=pd.Timedelta(weeks=k)) for k in range(1, weeks_of_history + 1)
]
forecast = pd.concat(past_weeks).groupby(level=0).mean().loc[real_prices.index]

plan = optimise(battery, forecast, days_per_window=1)

expected = plan["profit_gbp"].sum()
realised = profit_per_period(plan, real_prices, battery).sum()
benchmark = optimise(battery, real_prices)["profit_gbp"].sum()

print(f"Expected profit from the forecast:  £{expected:,.2f}")
print(f"Actual profit:                      £{realised:,.2f}")
print(f"Benchmark with the real prices:     £{benchmark:,.2f}")
print(f"The forecast plan earned {realised / benchmark:.0%} of the benchmark")
