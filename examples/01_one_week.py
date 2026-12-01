from battery_arbitrage import load_battery, load_prices, optimise

battery = load_battery("data/battery_parameters.csv")
prices = load_prices("data/market_prices.csv").loc["2018-01-01":"2018-01-07"]

schedule = optimise(battery, prices)

first_day = schedule.loc["2018-01-01"]
print(first_day[first_day["profit_gbp"] != 0].round(2).to_string())
print(f"\nProfit for the week: £{schedule['profit_gbp'].sum():,.2f}")
