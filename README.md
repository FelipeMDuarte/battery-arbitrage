# Battery arbitrage

This Python package schedules a price-taking battery across two electricity markets.
It uses a mixed-integer model (PuLP and HiGHS) that makes a separate decision every
half hour in Market 1 and commits the same power for the full hour in Market 2. The
model tracks stored energy, charging and discharging losses, shared power limits and
the wear of each cycle. It optimises `days_per_window` days at a time, 30 by default,
and carries the remaining energy forward. On the supplied 2018–2020 prices, the
battery earns £182,029 in cash from trading, £60,662 a year, and runs 511 cycles a
year.

## About this project

The project has two approaches to the solution: one uses a solver and the other uses
dynamic programming. Initially, I made the second one just to check the results of the
model, because I doubted them. Later, it showed me how much the solver lost by cutting
the problem into short windows, which is why the default window is now 30 days. I kept
both, hoping the comparison would be interesting.

## Battery wear

Wear is a price per cycle that the optimiser charges itself so it only trades when the
spread is worth part of the battery's life. It is not a cash cost. The spreadsheet
gives two lives, 10 years and 5,000 cycles. Spreading the £500,000 capex over the
5,000 cycles gives £100 a cycle, which is what `load_battery` sets. At that price the
battery runs about 235 cycles a year and reaches the end of its calendar life with
more than half its cycles unused, so the examples use £40 a cycle (£10 per MWh taken
out of storage), the price at which both lives end together.

| Cost per cycle | Cycles a year | Cash a year | Life ends after | Cash over its life |
|---|---:|---:|---|---:|
| £100 | 235 | £41,801 | 10 years | £418,007 |
| £60 | 405 | £55,419 | 10 years | £554,191 |
| £40 | 511 | £60,662 | 9.8 years, out of cycles | £593,387 |

At £40 a cycle, the cash over the battery's life covers the £500,000 capex and about
£49,000 of fixed costs before discounting, but the return is only about 2% a year, so
in real terms the battery barely pays for itself. The 0.001% capacity loss per cycle,
about 5% over 5,000 cycles, is left out.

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
The three-year run takes about 25 seconds.

| Year | Market 1 | Market 2 | Cash | Cycles |
|---|---:|---:|---:|---:|
| 2018 | −£51,733 | £113,040 | £61,306 | 498 |
| 2019 | −£37,054 | £92,479 | £55,425 | 510 |
| 2020 | −£22,466 | £87,764 | £65,298 | 525 |
| Total | | | £182,029 | |

Figures are rounded independently. Cash is what the battery receives for selling
power minus what it pays to buy it. Wear, capex and fixed operating costs are not
deducted.

Market 2 is on average £3.51/MWh above the hourly Market 1 price and higher in 80% of
hours, so the battery buys 74% of its energy in Market 1 and sells 92% in Market 2.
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

The windows keep each solve small. At £40 a cycle, solving the three years in a
single window takes about 80 seconds and earns only 0.04% more than 30-day windows,
which take about 25 seconds. Each window receives the previous window's ending
energy, but sees only its own prices and assigns no value to energy left at its end. It can therefore miss a
profitable trade across the boundary. The test
`test_short_windows_can_miss_a_trade_across_days` shows a two-day example that earns
£99 when solved together and £0 with separate daily windows. Over the three years,
30-day windows earn 0.5% more than 7-day windows at £40 a cycle, and 2% more at £100,
in about the same time.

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
from dataclasses import replace

from battery_arbitrage import load_battery, load_prices, optimise

battery = replace(load_battery("data/battery_parameters.csv"), cycle_cost_gbp=40)
prices = load_prices("data/market_prices.csv").loc["2018-01"]
schedule = optimise(battery, prices)
print((schedule["profit_gbp"] + schedule["wear_gbp"]).sum())  # cash
```

The schedule reports power traded in each market in MW, stored energy at the end of
each half hour in MWh, and the wear and the profit after wear in pounds. To model a
different battery, pass your own `Battery` with capacity, charge and discharge limits,
efficiencies and cost per cycle. `Battery` rejects a capacity that is not positive,
negative power limits or cycle cost and efficiencies outside the range from 0 to 1.

To value a schedule at other prices, such as a plan made from a forecast, call
`profit_per_period(schedule, prices, battery)`. Both tables must cover the same
timestamps.

## Other examples

- `examples/01_one_week.py` shows the first week's cash and the first day's trades.
- `examples/03_with_prediction.py` plans January 2019 one day at a time. Each half
  hour's forecast is the average price of the same half hour over the previous four
  weeks. Valued at observed prices, the plan earns £2,389.06 after wear, or 75% of the
  £3,174.29 benchmark from planning with the observed prices in the same one-day
  windows. Using only last week's price earns 61%. Change `weeks_of_history` and
  `real_prices` in the script to try other history lengths and periods.
- `examples/04_pulp_vs_dp.py` compares the 30-day model with dynamic programming. Run
  it with the same Python interpreter as the main example.

Dynamic programming tries a grid of stored-energy levels over the full three years.
For each hour it keeps the best result that reaches each level, then reconstructs
the schedule from the best final state. The grid includes the battery's exact capacity.

| Method | Cash minus wear | Time |
|---|---:|---:|
| PuLP + HiGHS, 30-day windows | £120,676 | 25 s |
| Dynamic programming, 0.1 MWh grid | £119,269 | 9 s |
| Dynamic programming, 0.05 MWh grid | £120,689 | 232 s |

A finer grid allows more energy levels and takes longer to solve. The 0.1 MWh grid
gets within 1.2% of the solver in a third of the time, and the 0.05 MWh grid matches
it. The comparison does not establish the global optimum with continuous energy
levels.
