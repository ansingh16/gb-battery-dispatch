"""Price (APX market index, a stand-in for the day-ahead auction) from demand, wind, solar and past prices."""

import lightgbm as lgb
import numpy as np
import pandas as pd

from .backtest import fit_window, month_rows, walk_forward
from .config import INTERVAL_PARAMS, PRICE_HISTORY, PRICE_TRAIN_FROM, QUANTILES
from .periods import by_day, lookup, slots
from .solar import rescaled_neso


def price_inputs(price, all_dates, dates):
    """Price lags known at 08:30 UTC on D-1, for the half hours in dates."""
    daily = by_day(price, all_dates)
    out = pd.DataFrame({"price_d2": lookup(daily.shift(2), dates), "price_d7": lookup(daily.shift(7), dates),
                        "price_slot7": lookup(daily.rolling(7, min_periods=4).mean().shift(2), dates)})
    last_known = (dates - pd.Timedelta(days=1)).dt.tz_localize("UTC") + pd.Timedelta(hours=7, minutes=30)
    for name, n in [("level24", 48), ("level7", 336)]:
        rolled = price.rolling(n, min_periods=int(n * 0.7)).mean()
        out[name] = rolled.reindex(pd.DatetimeIndex(last_known)).to_numpy()
    return out


def system_inputs(demand, wind, solar, dates):
    """Demand, wind, solar and the shape of residual demand, never looking past the end of the day.

    Demand is already net of local solar, so solar is an input of its own and is not subtracted again.
    """
    residual = demand - wind
    day = residual.groupby(dates)
    out = pd.DataFrame({"demand": demand, "wind": wind, "residual": residual, "solar": solar})
    out["day_mean"], out["day_max"], out["day_min"] = (day.transform(f) for f in ["mean", "max", "min"])
    out["day_rank"] = day.rank(pct=True)
    out["ramp"] = day.shift(-2).fillna(residual) - day.shift(2).fillna(residual)
    same = by_day(residual, dates)
    out["vs_d2"] = residual - lookup(same.shift(2), dates)
    out["vs_week"] = residual - lookup(same.rolling(7, min_periods=4).mean().shift(1), dates)
    return out


def price_table(table, demand, wind_model, solar_model):
    """Every input of the price model. Wind and solar are averages of the models and NESO's forecasts."""
    dates = table.loc[table["date"] >= PRICE_HISTORY, "date"]
    index = dates.index
    windfor, neso = table.loc[index, "wind_benchmark"], rescaled_neso(table)[index]
    wind = ((wind_model.reindex(index) + windfor) / 2).fillna(windfor)
    model = solar_model.reindex(index)
    solar = ((model + neso) / 2).fillna(model).fillna(neso)  # before April 2024 only NESO's forecast exists
    calendar = pd.DataFrame({"slot": slots(index), "weekday": dates.dt.dayofweek, "day_of_year": dates.dt.dayofyear})
    system = system_inputs(demand.reindex(index), wind, solar, dates)
    return pd.concat([system, price_inputs(table["price"], table["date"], dates), calendar], axis=1), dates


def forecast_price(price, X, dates, months):
    """Price in £/MWh: LightGBM on the price itself."""
    target = price[X.index]
    usable = target.notna() & (dates >= PRICE_TRAIN_FROM) & X.notna().all(axis=1)
    return walk_forward(X, target, usable, dates, months)


def price_intervals(forecast, X, dates, price, months, params=INTERVAL_PARAMS):
    """Forecast plus quantiles of its past out-of-sample errors, refitted monthly."""
    index = forecast.index
    d, error = dates[index], price[index] - forecast
    hints = X.loc[index, ["slot", "residual", "wind", "level7"]].copy()
    hints.insert(0, "forecast", forecast)
    out = []
    for month in months:
        past, rows = error.notna() & fit_window(d, month), index[month_rows(d, month)]
        q = np.column_stack([
            lgb.LGBMRegressor(objective="quantile", alpha=k, **params).fit(hints[past], error[past])
            .predict(hints.loc[rows]) for k in QUANTILES])
        q = pd.DataFrame(np.sort(q, axis=1), index=rows, columns=QUANTILES)  # quantiles must not cross
        out.append(q.add(forecast[rows], axis=0))
    return pd.concat(out)
