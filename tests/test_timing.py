"""Nothing published after 08:30 UTC the day before delivery may reach a forecast."""

import numpy as np
import pandas as pd
import pytest

from gb_battery.backtest import walk_forward
from gb_battery.price import price_inputs, system_inputs
from gb_battery.solar import implied_capacity, rescaled_neso

DAYS = ["2025-10-20", "2025-10-25", "2025-10-26", "2025-10-27", "2025-11-10"]  # clocks go back on the 26th
WRONG = 1e6


@pytest.mark.parametrize("day", DAYS)
def test_price_lags_ignore_prices_from_the_cut_off_on(dates, random_series, day):
    price = random_series(0, 150)
    day = pd.Timestamp(day)
    cut_off = (day - pd.Timedelta(days=1)).tz_localize("UTC") + pd.Timedelta(hours=8)
    rows = dates.index[dates == day]
    expected = price_inputs(price, dates, dates).loc[rows]
    assert expected.notna().all().all()
    spoiled = price_inputs(price.where(price.index < cut_off, WRONG), dates, dates).loc[rows]
    pd.testing.assert_frame_equal(spoiled, expected)


@pytest.mark.parametrize("day", DAYS)
def test_system_inputs_ignore_forecasts_for_later_days(dates, random_series, day):
    day = pd.Timestamp(day)
    parts = [random_series(20_000, 40_000), random_series(0, 15_000), random_series(0, 10_000)]
    rows = dates.index[dates == day]
    expected = system_inputs(*parts, dates).loc[rows]
    spoiled = system_inputs(*[p.where(dates <= day, WRONG) for p in parts], dates).loc[rows]
    pd.testing.assert_frame_equal(spoiled, expected)


@pytest.mark.parametrize("day", DAYS)
def test_recent_solar_ratios_use_output_up_to_two_days_before(dates, random_series, day):
    day = pd.Timestamp(day)
    solar, radiation, neso = random_series(0, 9_000), random_series(0, 800), random_series(0, 9_000)
    known = dates <= day - pd.Timedelta(days=2)
    rows = dates == day
    table = pd.DataFrame({"date": dates, "solar": solar, "solar_benchmark": neso})
    spoiled = table.assign(solar=solar.where(known, WRONG))
    assert implied_capacity(solar, radiation, dates)[rows].notna().all()
    pd.testing.assert_series_equal(implied_capacity(spoiled["solar"], radiation, dates)[rows],
                                   implied_capacity(solar, radiation, dates)[rows])
    pd.testing.assert_series_equal(rescaled_neso(spoiled)[rows], rescaled_neso(table)[rows])


def test_monthly_refit_never_trains_on_the_day_before_the_month_or_later(dates, random_series):
    X = pd.DataFrame({"a": random_series(0, 1), "b": random_series(0, 1)})
    target = X["a"] * 10
    month = pd.Timestamp("2025-11-01")
    small = dict(n_estimators=20, min_child_samples=5, verbose=-1, random_state=0, n_jobs=1)
    usable = pd.Series(True, index=dates.index)
    clean = walk_forward(X, target, usable, dates, [month], params=small)
    spoiled = walk_forward(X, target.where(dates <= "2025-10-30", WRONG), usable, dates, [month], params=small)
    pd.testing.assert_series_equal(spoiled, clean)
    leaky = walk_forward(X, target.where(dates <= "2025-10-29", WRONG), usable, dates, [month], params=small)
    assert not np.allclose(leaky, clean)  # the check notices a change on the last day allowed
    assert (dates[clean.index] >= month).all()
