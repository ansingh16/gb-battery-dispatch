"""Errors, capture rates and their bootstrap intervals, from resampling whole days or blocks of days."""

import numpy as np
import pandas as pd


def _draws(n, repeats=10_000, block=1):
    """Row numbers of each resample. Blocks of consecutive days keep errors that last for days together."""
    rng = np.random.default_rng(0)
    if block == 1:
        return rng.integers(0, n, size=(repeats, n))
    starts = rng.integers(0, n, size=(repeats, -(-n // block)))
    return ((starts[:, :, None] + np.arange(block)) % n).reshape(repeats, -1)[:, :n]


def mae_difference(a, b, days, block=1):
    """Mean of |a| minus mean of |b|, with a 95% interval from resampling days, or blocks of days."""
    gap = (a.abs() - b.abs()).groupby(days).agg(["sum", "size"]).to_numpy()
    sample = gap[_draws(len(gap), block=block)].sum(axis=1)
    sample = sample[:, 0] / sample[:, 1]
    return gap[:, 0].sum() / gap[:, 1].sum(), np.percentile(sample, 2.5), np.percentile(sample, 97.5)


def scores(rows, actual, forecasts, reference):
    """MAE, bias and RMSE of each forecast on the same rows, and the MAE difference from the reference."""
    errors = pd.DataFrame({name: rows[column] - rows[actual] for name, column in forecasts.items()})
    mae = errors.abs().mean()
    out = pd.DataFrame({"MAE": mae, "MAE / mean": mae / rows[actual].mean(), "bias": errors.mean(),
                        "RMSE": np.sqrt((errors**2).mean())})
    for name in forecasts:
        if name != reference:
            out.loc[name, [f"minus {reference}", "low", "high"]] = mae_difference(
                errors[name], errors[reference], rows["date"])
    return out


def capture(profit, best, block=1):
    """Total profit over the best possible, with a 95% interval from resampling days, or blocks of days.

    With the difference of two profits as the first argument, it gives the gap between two capture rates.
    """
    draws = _draws(len(best), block=block)
    sample = profit.to_numpy()[draws].sum(axis=1) / best.to_numpy()[draws].sum(axis=1)
    return profit.sum() / best.sum(), np.percentile(sample, 2.5), np.percentile(sample, 97.5)
