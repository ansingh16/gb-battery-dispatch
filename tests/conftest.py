import numpy as np
import pandas as pd
import pytest


def half_hours(first, last):
    """Local days from first to last: UTC half hours and their Europe/London dates."""
    after = pd.Timestamp(last) + pd.Timedelta(days=1)
    local = pd.date_range(first, after, freq="30min", tz="Europe/London", inclusive="left")
    return pd.Series(local.tz_localize(None).normalize(), index=local.tz_convert("UTC"), name="date")


@pytest.fixture
def dates():
    """Sixty days across the October 2025 clock change."""
    return half_hours("2025-09-15", "2025-11-13")


@pytest.fixture
def random_series(dates):
    rng = np.random.default_rng(0)
    return lambda low, high: pd.Series(rng.uniform(low, high, len(dates)), index=dates.index)
