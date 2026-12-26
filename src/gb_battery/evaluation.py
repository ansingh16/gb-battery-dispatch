"""Errors, day-level bootstrap intervals and capture rates."""

import numpy as np
import pandas as pd


def _draws(n, repeats=10_000):
    return np.random.default_rng(0).integers(0, n, size=(repeats, n))


def mae_difference(a, b, days):
    """Mean of |a| minus mean of |b|, with a 95% interval from resampling whole days."""
    gap = (a.abs() - b.abs()).groupby(days).agg(["sum", "size"]).to_numpy()
    sample = gap[_draws(len(gap))].sum(axis=1)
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


def capture(profit, best):
    """Total profit over the best possible, with a 95% interval from resampling whole days."""
    draws = _draws(len(best))
    sample = profit.to_numpy()[draws].sum(axis=1) / best.to_numpy()[draws].sum(axis=1)
    return profit.sum() / best.sum(), np.percentile(sample, 2.5), np.percentile(sample, 97.5)
