import numpy as np
import pandas as pd
import pytest
from conftest import half_hours

from gb_battery.battery import STEP, dispatch, schedule, settle
from gb_battery.config import BATTERY

EMPTY = BATTERY | {"start_mwh": 0.0}
ETA = np.sqrt(0.9)
CASES = {  # prices, degradation cost, profit worked out by hand (notebook 06, step 3)
    "buy 2 MWh at 10, sell 1.8 at 100": ([10] * 4 + [100] * 4, 0, 160.0),
    "the same with £10 of wear": ([10] * 4 + [100] * 4, 10, 142.0),
    "flat prices": ([50] * 8, 0, 0.0),
    "losses eat a 5% spread": ([100] * 4 + [105] * 4, 0, 0.0),
    "a 12% spread is just worth it": ([100] * 4 + [112] * 4, 0, 1.6),
    "but not after wear": ([100] * 4 + [112] * 4, 10, 0.0),
    "six chances, two cycles allowed": (([0] * 4 + [100] * 4) * 6, 0, 400 * ETA),
}


@pytest.mark.parametrize("case", CASES)
def test_hand_worked_cases(case):
    prices, wear, expected = CASES[case]
    c, d, _ = schedule(prices, EMPTY, degradation=wear)
    assert settle(c, d, prices, wear) == pytest.approx(expected, abs=1e-6)


@pytest.mark.parametrize("periods", [46, 48, 50])
def test_schedule_respects_every_limit(periods):
    prices = np.random.default_rng(periods).normal(50, 80, periods)  # plenty of negative prices
    c, d, stored = schedule(prices, degradation=0)
    tiny = 1e-6
    assert (c >= -tiny).all() and (c <= 1 + tiny).all() and (d >= -tiny).all() and (d <= 1 + tiny).all()
    assert (np.minimum(c, d) < tiny).all()  # never both at once
    assert (stored >= -tiny).all() and (stored <= 2 + tiny).all()
    assert stored[-1] == pytest.approx(BATTERY["start_mwh"])
    before = np.concatenate([[BATTERY["start_mwh"]], stored[:-1]])
    np.testing.assert_allclose(stored, before + STEP * (ETA * c - d / ETA), atol=1e-6)
    assert STEP * (d / ETA).sum() <= 2 * BATTERY["energy_mwh"] + tiny


def test_switch_stops_burning_energy_at_negative_prices():
    prices = np.full(48, -50.0)
    both = [(np.minimum(*schedule(prices, degradation=0, integer=flag)[:2]) > 1e-6).any() for flag in [False, True]]
    assert both == [True, False]


def test_dispatch_settles_at_actual_prices_and_skips_days_with_gaps():
    dates = half_hours("2025-06-01", "2025-06-04")
    rng = np.random.default_rng(0)
    table = pd.DataFrame({"date": dates, "price": rng.uniform(0, 150, len(dates))})
    table.iloc[60, 1] = np.nan  # second day
    plans = pd.DataFrame({"guess": rng.uniform(0, 150, len(dates))}, index=dates.index)
    strategies = {"perfect foresight": "price", "guess": "guess"}
    daily, schedules = dispatch(table, plans, planning=dict.fromkeys(strategies, 10.0), strategies=strategies)
    assert list(daily.index) == list(pd.to_datetime(["2025-06-01", "2025-06-03", "2025-06-04"]))
    assert (daily["guess"] <= daily["perfect foresight"] + 1e-6).all()
    first = schedules["guess"].loc[dates.index[:48]]
    earned = settle(first["charge"], first["discharge"], table["price"].iloc[:48])
    assert daily["guess"].iloc[0] == pytest.approx(earned)
