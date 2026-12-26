import numpy as np
import pandas as pd
import pytest

from gb_battery.evaluation import _draws, capture, mae_difference, scores
from gb_battery.price import price_intervals


def test_scores_against_a_reference():
    days = pd.Series(np.repeat(pd.date_range("2026-01-01", periods=30), 48))
    rows = pd.DataFrame({"date": days, "actual": 100.0, "good": 101.0, "bad": 95.0})
    out = scores(rows, "actual", {"bad": "bad", "good": "good"}, "bad")
    assert out.loc["good", "MAE"] == 1 and out.loc["bad", "bias"] == -5
    assert out.loc["good", ["minus bad", "low", "high"]].tolist() == [-4, -4, -4]


def test_capture_rate():
    best = pd.Series(np.random.default_rng(0).uniform(50, 150, 200))
    assert capture(best, best) == pytest.approx((1, 1, 1))
    share, low, high = capture(best * np.tile([0.5, 0.9], 100), best)
    assert low < share < high and 0.6 < share < 0.8


def test_intervals_have_the_width_of_a_95_percent_interval():
    rng = np.random.default_rng(1)
    profit, best = pd.Series(rng.normal(0.6, 0.2, 400)), pd.Series(np.ones(400))
    share, low, high = capture(profit, best)
    expected = 1.96 * profit.std() / np.sqrt(400)
    assert high - share == pytest.approx(expected, rel=0.05)
    assert share - low == pytest.approx(expected, rel=0.05)
    errors, days = pd.Series(rng.normal(0, 1, 400)), pd.Series(pd.date_range("2025-01-01", periods=400))
    gap, low, high = mae_difference(errors, errors * 0, days)
    assert (high - low) / 2 == pytest.approx(1.96 * errors.abs().std() / np.sqrt(400), rel=0.05)


def test_blocks_keep_neighbouring_days_together_and_widen_intervals_when_days_are_alike():
    draws = _draws(100, repeats=50, block=7)
    assert draws.shape == (50, 100) and draws.min() >= 0 and draws.max() < 100
    assert ((np.diff(draws[:, :7], axis=1) % 100) == 1).all()
    fortnights = pd.Series(np.repeat(np.random.default_rng(0).uniform(0.3, 0.9, 30), 14))
    best = pd.Series(np.ones(len(fortnights)))
    single, blocks = capture(fortnights, best), capture(fortnights, best, block=28)
    assert single[0] == blocks[0]
    assert blocks[2] - blocks[1] > 2 * (single[2] - single[1])


def test_price_intervals_are_ordered_and_centred_on_past_errors(dates, random_series):
    forecast = random_series(50, 100)
    price = forecast + random_series(-10, 10)
    X = pd.DataFrame({"slot": 1, "residual": random_series(0, 1), "wind": random_series(0, 1), "level7": 80.0})
    small = dict(n_estimators=20, min_child_samples=50, verbose=-1, random_state=0, n_jobs=1)
    q = price_intervals(forecast, X, dates, price, [pd.Timestamp("2025-11-01")], params=small)
    assert (np.diff(q.to_numpy(), axis=1) >= 0).all()
    inside = (price[q.index] >= q[0.05]) & (price[q.index] <= q[0.95])
    assert 0.8 < inside.mean() <= 1
