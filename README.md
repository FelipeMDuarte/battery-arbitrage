# Battery arbitrage

This Python package schedules a price-taking battery across two electricity markets.
It uses a mixed-integer model (PuLP and HiGHS) that makes a separate decision every
half hour in Market 1 and commits the same power for the full hour in Market 2. The
model tracks stored energy, charging and discharging losses, shared power limits and
the wear of each cycle. It optimises `days_per_window` days at a time, 7 by default,
and carries the remaining energy forward. On the supplied 2018–2020 prices, the
schedule earns £54,006 after wear.

## About this project

The project has two approaches to the solution: one uses a solver and the other uses
dynamic programming. Initially, I made the second one just to check the results of the
model, because I doubted them. Later, it helped me understand why it could get better
results than the seven-day solver while running much faster than the solver with a
big window, so I decided to keep both, hoping the comparison would be interesting.

## Battery wear

Each MWh taken out of storage costs £25 of wear: the £500,000 capex spread over the
5,000-cycle life of the 4 MWh battery. Without it, the schedule cycled more than three
times a day for an average margin of about £16 per MWh sold, and would have used up its
cycle life in about four years. With it, the battery only trades when the spread also
pays for the wear, and cycles about 240 times a year.

The battery still doesn't pay back. It earns about £42,000 a year in cash, or about
£420,000 over its 10-year life, against £500,000 of capex and £5,000 a year of fixed
costs. At 240 cycles a year it reaches the end of its calendar life with about half
its cycles unused, so £25/MWh overstates the wear and a lower cost would trade more.
The 0.001% capacity loss per cycle, about 2.4% over 10 years, is left out.

## Setup and run

Run these commands from the project root with Python 3.12 or newer. The reference
results were run with Python 3.13, PuLP 4.3.1 and HiGHS 1.16.0.

```bash
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python examples/02_three_years.py
.venv/bin/python -m pytest
```

On Windows, use `.\.venv\Scripts\python.exe` instead of `.venv/bin/python`.
The three-year run takes about 20 seconds.

| Year | Market 1 | Market 2 | Wear | Profit | Cycles |
|---|---:|---:|---:|---:|---:|
| 2018 | −£31,013 | £75,518 | −£25,955 | £18,550 | 260 |
| 2019 | −£16,510 | £51,331 | −£21,459 | £13,362 | 215 |
| 2020 | −£9,701 | £56,175 | −£24,380 | £22,094 | 244 |
| Total | | | | £54,006 | |

Figures are rounded independently. The market columns are the cash received for
selling power minus the cash paid to buy it. Capex and fixed operating costs are not
deducted.

Market 2 is on average £3.51/MWh above the hourly Market 1 price and higher in 80% of
hours, so the battery buys 85% of its energy in Market 1 and sells 96% in Market 2.
That is why Market 1 shows a cost and Market 2 the income.

Some trades earn exactly the same in either market. The solver can then split them
between markets in more than one way, so the Market 1 and Market 2 columns may differ
slightly between runs or solver versions. The yearly totals don't change.

## Dispatch model

The battery starts empty. In each half hour, the solver sums the power committed in
both markets before applying the charge or discharge limit. A binary variable selects
which direction is allowed and the energy balance keeps the battery between zero and
4 MWh. An hourly Market 2 decision uses the same power in both half hours and counts
towards the battery's limits in both.

The seven-day windows shorten the solve. Each window receives the previous window's
ending energy, but sees only its own prices and assigns no value to energy left at
its end. It can therefore miss a profitable trade across the boundary. The test
`test_short_windows_can_miss_a_trade_across_days` shows a two-day example that earns
£99 when solved together and £0 with separate daily windows.

## Data and package usage

`data/market_prices.csv` contains one row per half hour. `load_prices` fills a blank
Market 2 price on the second half hour from its hour's price and ignores any other
columns. The dispatch functions require consecutive half hours, a start on the hour,
and a single Market 2 price for each complete hour. Prices are in £/MWh and can be
negative.

The CSVs were converted from the supplied spreadsheets. At the start of British
Summer Time, the original sheet labelled the 01:00 and 01:30 rows as 02:00 and 02:30.
Those labels were corrected by row position. `data/battery_parameters.csv` gives both
efficiency values as energy lost (5%), so `load_battery` converts them to 95%
efficiency.

```python
from battery_arbitrage import load_battery, load_prices, optimise

battery = load_battery("data/battery_parameters.csv")
prices = load_prices("data/market_prices.csv").loc["2018-01"]
schedule = optimise(battery, prices)
print(schedule["profit_gbp"].sum())
```

The schedule reports power traded in each market in MW, stored energy at the end of
each half hour in MWh, the wear and the profit after wear in pounds. To model a
different battery, pass your own `Battery` with capacity, charge and discharge limits,
efficiencies and cost per cycle. `Battery` rejects a capacity that is not positive,
negative power limits or cycle cost and efficiencies outside the range from 0 to 1.

To value a schedule at other prices, such as a plan made from a forecast, call
`profit_per_period(schedule, prices, battery)`. Both tables must cover the same timestamps.

## Other examples

- `examples/01_one_week.py` shows the first week's result and the first day's trades.
- `examples/03_with_prediction.py` plans January 2019 one day at a time. Each half
  hour's forecast is the average price of the same half hour over the previous four
  weeks. Valued at observed prices, the plan earns £520.42 after wear, or 30% of the
  £1,726.08 benchmark from running the seven-day optimiser with observed prices. Using
  only last week's price instead earns 17%. Change `weeks_of_history` and `real_prices` in the
  script to try other history lengths and periods.
- `examples/04_pulp_vs_dp.py` compares the seven-day model with dynamic programming. Run
  it with the same Python interpreter as the main example.

Dynamic programming tries a grid of stored-energy levels over the full three years.
For each hour it keeps the best result that reaches each level, then reconstructs
the schedule from the best final state. The grid includes the battery's exact capacity.

| Method | Profit after wear |
|---|---:|
| PuLP + HiGHS, seven-day windows | £54,006 |
| Dynamic programming, 0.1 MWh grid | £54,330 |
| Dynamic programming, 0.05 MWh grid | £55,147 |

A finer grid allows more energy levels and takes longer to solve. Both grids beat the
seven-day model because they consider trades across the full horizon. The
comparison does not establish the global optimum with continuous energy levels.
