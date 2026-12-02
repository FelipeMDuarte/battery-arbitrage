from dataclasses import replace

from battery_arbitrage import load_battery, load_prices, optimise

# £40 a cycle uses up the 5,000-cycle life in about 10 years (see the README).
battery = replace(load_battery("data/battery_parameters.csv"), cycle_cost_gbp=40)
prices = load_prices("data/market_prices.csv").loc["2018-01-01":"2018-01-07"]

schedule = optimise(battery, prices)

first_day = schedule.loc["2018-01-01"]
print(first_day[first_day["profit_gbp"] != 0].round(2).to_string())
cash = (schedule["profit_gbp"] + schedule["wear_gbp"]).sum()
print(f"\nCash for the week: £{cash:,.2f}")
