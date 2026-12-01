import pytest

from battery_arbitrage import load_prices
from battery_arbitrage.prices import PERIODS_PER_DAY


@pytest.fixture(scope="session")
def first_week():
    return load_prices("dados/precos_mercados.csv").iloc[: 7 * PERIODS_PER_DAY]
