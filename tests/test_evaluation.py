import numpy as np
import pandas as pd
import pytest

from gb_battery.evaluation import capture, scores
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


def test_price_intervals_are_ordered_and_centred_on_past_errors(dates, random_series):
    forecast = random_series(50, 100)
    price = forecast + random_series(-10, 10)
    X = pd.DataFrame({"slot": 1, "residual": random_series(0, 1), "wind": random_series(0, 1), "level7": 80.0})
    small = dict(n_estimators=20, min_child_samples=50, verbose=-1, random_state=0, n_jobs=1)
    q = price_intervals(forecast, X, dates, price, [pd.Timestamp("2025-11-01")], params=small)
    assert (np.diff(q.to_numpy(), axis=1) >= 0).all()
    inside = (price[q.index] >= q[0.05]) & (price[q.index] <= q[0.95])
    assert 0.8 < inside.mean() <= 1
