from numbers import Integral

import pandas as pd
import pulp

from .battery import Battery
from .prices import HOURS_PER_PERIOD, PERIODS_PER_DAY, PERIODS_PER_HOUR, validate_prices
from .schedule import build_schedule


def optimise(
    battery: Battery, prices: pd.DataFrame, days_per_window: int = 30
) -> pd.DataFrame:
    """Optimise window by window, carrying the energy left in one window to the next."""
    validate_prices(prices)
    _validate_days_per_window(days_per_window)

    window_size = days_per_window * PERIODS_PER_DAY
    stored_mwh = 0.0
    windows = []
    for start in range(0, len(prices), window_size):
        window_prices = prices.iloc[start : start + window_size]
        schedule = _WindowModel(battery, window_prices, stored_mwh).solve()
        stored_mwh = schedule["stored_mwh"].iloc[-1]
        windows.append(schedule)
    return pd.concat(windows)


def _validate_days_per_window(days_per_window) -> None:
    is_integer = isinstance(days_per_window, Integral)
    is_bool = isinstance(days_per_window, bool)  # True and False are integers in Python
    if not is_integer or is_bool or days_per_window < 1:
        raise ValueError("days_per_window must be a positive whole number")


def _hour_of(period: int) -> int:
    return period // PERIODS_PER_HOUR


def _values(variables: dict, keys) -> list[float]:
    """The value the solver chose for each variable, in the order of keys."""
    return [variables[key].value() for key in keys]


class _WindowModel:
    """The optimisation problem for one window: decisions, battery rules and profit."""

    def __init__(self, battery: Battery, prices: pd.DataFrame, start_mwh: float):
        self.battery = battery
        self.prices = prices
        self.start_mwh = start_mwh
        half_hours = range(len(prices))
        hours = range(len(prices) // PERIODS_PER_HOUR)
        self.half_hours = half_hours

        self.model = pulp.LpProblem("battery", pulp.LpMaximize)
        add_variables = self.model.add_variable_dicts
        self.buy_market1 = add_variables("buy_market1", half_hours, lowBound=0)
        self.sell_market1 = add_variables("sell_market1", half_hours, lowBound=0)
        # One decision per hour: a Market 2 trade lasts the whole hour.
        self.buy_market2 = add_variables("buy_market2", hours, lowBound=0)
        self.sell_market2 = add_variables("sell_market2", hours, lowBound=0)
        self.is_charging = add_variables("is_charging", half_hours, cat="Binary")
        self.stored = add_variables(
            "stored", half_hours, lowBound=0, upBound=battery.capacity_mwh
        )

        self._add_power_limits()
        self._add_energy_balance()
        # self._add_daily_cycle_limit(4)
        self.model += self._total_profit()

    def solve(self) -> pd.DataFrame:
        status = self.model.solve(pulp.HiGHS(msg=False)).status
        if status != pulp.LpSolveStatus.Optimal:
            raise RuntimeError(f"the solver found no solution: {status.name}")
        return build_schedule(self.prices, self._dispatch(), self.battery)

    def _bought_mw(self, period: int):
        return self.buy_market1[period] + self.buy_market2[_hour_of(period)]

    def _sold_mw(self, period: int):
        return self.sell_market1[period] + self.sell_market2[_hour_of(period)]

    def _add_daily_cycle_limit(self, cycles_per_day: float) -> None:
        periods = pd.Series(self.half_hours, index=self.prices.index)
        for _, day in periods.groupby(self.prices.index.date):
            taken_out_mwh = pulp.lpSum(
                self._sold_mw(p) * HOURS_PER_PERIOD / self.battery.discharge_efficiency
                for p in day
            )
            self.model += taken_out_mwh <= cycles_per_day * self.battery.capacity_mwh

    def _add_power_limits(self) -> None:
        # is_charging stops the battery buying in one market and selling in the other
        # during the same half hour.
        for period in self.half_hours:
            charging = self.is_charging[period]
            charge_limit_mw = self.battery.max_charge_mw * charging
            discharge_limit_mw = self.battery.max_discharge_mw * (1 - charging)
            self.model += self._bought_mw(period) <= charge_limit_mw
            self.model += self._sold_mw(period) <= discharge_limit_mw

    def _add_energy_balance(self) -> None:
        stored_before = self.start_mwh
        for period in self.half_hours:
            bought_mwh = self._bought_mw(period) * HOURS_PER_PERIOD
            sold_mwh = self._sold_mw(period) * HOURS_PER_PERIOD
            energy_in = bought_mwh * self.battery.charge_efficiency
            energy_out = sold_mwh / self.battery.discharge_efficiency
            self.model += self.stored[period] == stored_before + energy_in - energy_out
            stored_before = self.stored[period]

    def _total_profit(self):
        price_market1 = self.prices["market1"].to_list()
        price_market2 = self.prices["market2"].iloc[::PERIODS_PER_HOUR].to_list()
        wear_per_mwh_sold = (
            self.battery.wear_gbp_per_mwh / self.battery.discharge_efficiency
        )
        profit_rates = []
        for period in self.half_hours:
            hour = _hour_of(period)
            net_market1_mw = self.sell_market1[period] - self.buy_market1[period]
            net_market2_mw = self.sell_market2[hour] - self.buy_market2[hour]
            market1_cash_rate = price_market1[period] * net_market1_mw
            market2_cash_rate = price_market2[hour] * net_market2_mw
            wear_rate = wear_per_mwh_sold * self._sold_mw(period)
            profit_rates.append(market1_cash_rate + market2_cash_rate - wear_rate)
        return HOURS_PER_PERIOD * pulp.lpSum(profit_rates)

    def _dispatch(self) -> pd.DataFrame:
        hours = [_hour_of(period) for period in self.half_hours]
        dispatch = pd.DataFrame(
            {
                "buy_market1_mw": _values(self.buy_market1, self.half_hours),
                "sell_market1_mw": _values(self.sell_market1, self.half_hours),
                "buy_market2_mw": _values(self.buy_market2, hours),
                "sell_market2_mw": _values(self.sell_market2, hours),
                "stored_mwh": _values(self.stored, self.half_hours),
            },
            index=self.prices.index,
        )
        # The solver may overshoot a limit by a tiny amount, like 4.0000001 MWh.
        dispatch["stored_mwh"] = dispatch["stored_mwh"].clip(
            0, self.battery.capacity_mwh
        )
        return dispatch
