"""Plans January 2019 from a price forecast and values the plan at the real prices.

The forecast is as simple as it gets: each half hour gets the price of the same half
hour one week earlier. To use your own model, produce a DataFrame in the same format.
"""

import pandas as pd

from battery_arbitrage import load_battery, load_prices, optimise, profit_per_period

battery = load_battery("dados/regras_bateria.csv")
prices = load_prices("dados/precos_mercados.csv")

real_prices = prices.loc["2019-01"]
forecast = prices.shift(freq=pd.Timedelta(days=7)).loc[real_prices.index]

plan = optimise(battery, forecast)
expected = plan["profit_gbp"].sum()
realised = profit_per_period(plan, real_prices).sum()
benchmark = optimise(battery, real_prices)["profit_gbp"].sum()

print(f"Expected profit from the forecast:  £{expected:,.2f}")
print(f"Actual profit:                      £{realised:,.2f}")
print(f"Benchmark with the real prices:     £{benchmark:,.2f}")
print(f"The forecast plan earned {realised / benchmark:.0%} of the benchmark")
