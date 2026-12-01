import numpy as np
import pandas as pd

PERIODS_PER_HOUR = 2
HOURS_PER_PERIOD = 1 / PERIODS_PER_HOUR
PERIODS_PER_DAY = 24 * PERIODS_PER_HOUR


def load_prices(file) -> pd.DataFrame:
    """Half-hourly market1 and market2 prices in £/MWh; other columns are dropped."""
    prices = pd.read_csv(
        file,
        usecols=["timestamp", "market1", "market2"],
        index_col="timestamp",
        parse_dates=True,
    )

    # The CSV may give Market 2 only on the hour: the next half hour repeats that price.
    is_second_half = np.arange(len(prices)) % PERIODS_PER_HOUR == 1
    previous_price = prices["market2"].shift()
    prices["market2"] = prices["market2"].fillna(previous_price.where(is_second_half))

    validate_prices(prices)
    return prices


def validate_prices(prices: pd.DataFrame) -> None:
    _check_timestamps(prices.index)
    _check_market_prices(prices)


def _check_timestamps(index: pd.Index) -> None:
    if not isinstance(index, pd.DatetimeIndex) or index.empty or index.hasnans:
        raise ValueError("prices need a valid, non-empty index of timestamps")

    if (index[1:] - index[:-1] != pd.Timedelta(hours=HOURS_PER_PERIOD)).any():
        raise ValueError("prices must come every 30 minutes, with no gaps")

    starts_on_the_hour = index[0] == index[0].floor("h")
    covers_whole_hours = len(index) % PERIODS_PER_HOUR == 0
    if not starts_on_the_hour or not covers_whole_hours:
        raise ValueError("prices must start on the hour and cover whole hours")


def _check_market_prices(prices: pd.DataFrame) -> None:
    if not {"market1", "market2"}.issubset(prices.columns):
        raise ValueError("prices need the columns market1 and market2")

    market_prices = prices[["market1", "market2"]]
    if market_prices.select_dtypes(include="number").shape[1] != 2:
        raise ValueError("prices must be numbers")
    if not np.isfinite(market_prices.to_numpy(dtype=float, na_value=np.nan)).all():
        raise ValueError("prices are missing or invalid")

    market2 = market_prices["market2"].to_numpy()
    if not np.array_equal(market2[::PERIODS_PER_HOUR], market2[1::PERIODS_PER_HOUR]):
        raise ValueError(
            "Market 2 must have the same price in both half hours of an hour"
        )
