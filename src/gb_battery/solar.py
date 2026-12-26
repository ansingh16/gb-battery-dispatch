"""Solar output (PV_Live) from archived ECMWF radiation, scaled by recently observed output."""

import numpy as np
import pandas as pd

from .backtest import walk_forward
from .config import ARCHIVE_START, RAW, SOLAR_HISTORY


def sun_height(times, lat, lon):
    """Cosine of the solar zenith angle (Spencer's series for declination and the equation of time)."""
    hour = times.hour + times.minute / 60
    g = 2 * np.pi / 365 * (times.dayofyear - 1 + (hour - 12) / 24)
    equation = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                         - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
    tilt = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    angle = np.deg2rad((hour * 60 + equation + 4 * lon) / 4 - 180)
    lat = np.deg2rad(lat)
    return np.asarray(np.sin(lat) * np.sin(tilt) + np.cos(lat) * np.cos(tilt) * np.cos(angle))


def split_radiation(hourly, sun):
    """Half-hourly radiation from hourly means of the hour before each label, shared out by sun height."""
    hour = sun.index.floor("h")
    up = sun.clip(lower=0)
    hour_mean = up.groupby(hour).transform("mean")
    split = (up / hour_mean).where(hour_mean > 0, 1.0)
    return hourly[sun.columns].reindex(hour + pd.Timedelta(hours=1)).set_axis(sun.index) * split


def solar_inputs(raw, dates, sun, weight):
    """Radiation and temperature by half hour, by point and weighted by capacity."""
    index = dates.index
    midpoint = index + pd.Timedelta(minutes=15)
    points, direct = (split_radiation(raw.pivot(index="time", columns="point", values=name), sun)
                      for name in ["shortwave_radiation", "direct_radiation"])
    hourly = raw.pivot(index="time", columns="point", values="temperature_2m")[sun.columns]
    dense = hourly.reindex(hourly.index.union(midpoint)).interpolate("time", limit=2, limit_area="inside")
    out = points.add_prefix("radiation_")
    out["radiation_mean"] = points.to_numpy() @ weight
    out["direct_mean"] = direct.to_numpy() @ weight
    out["temperature_mean"] = dense.reindex(midpoint).to_numpy() @ weight
    out["radiation_before"] = out["radiation_mean"].shift(2)
    out["radiation_after"] = out["radiation_mean"].shift(-2).where(dates.shift(-2) == dates, 0.0)
    out["radiation_day"] = out["radiation_mean"].groupby(dates).transform("mean")
    out["radiation_spread"] = points.std(axis=1)
    out["sun"] = sun.to_numpy() @ weight
    out["hour"] = index.hour + index.minute / 60
    out["day_of_year"] = index.dayofyear
    return out


def implied_capacity(output, radiation, dates):
    """Output over radiation (kW/m2) in the 28 days to D-2, for each half hour of day D."""
    daily = pd.DataFrame({"output": output, "radiation": radiation / 1000}).groupby(dates).sum()
    window = daily.rolling(28, min_periods=20).sum().shift(2)
    return dates.map(window["output"] / window["radiation"])


def rescaled_neso(table):
    """NESO's solar forecast times (output / forecast) over the 28 days to D-2."""
    neso, dates = table["solar_benchmark"], table["date"]
    daily = pd.DataFrame({"out": table["solar"].where(neso.notna()), "neso": neso}).groupby(dates).sum(min_count=40)
    window = daily.rolling(28, min_periods=20).sum().shift(2)
    return neso * dates.map(window["out"] / window["neso"])


def forecast_solar(table, weather, months, points=None):
    """Solar output in MW: LightGBM on output over the capacity implied by the last 28 days."""
    points = pd.read_csv(RAW / "solar_points.csv").set_index("point") if points is None else points
    rows = table[table["date"] >= SOLAR_HISTORY]
    dates, solar = rows["date"], rows["solar"]
    midpoint = rows.index + pd.Timedelta(minutes=15)
    sun = pd.DataFrame({p: sun_height(midpoint, points.loc[p, "lat"], points.loc[p, "lon"]) for p in points.index},
                       index=rows.index)
    weight = points["weight"].reindex(sun.columns).to_numpy()
    X = {source: solar_inputs(raw, dates, sun, weight) for source, raw in weather.items()}
    X = X["forecast"].where(dates >= ARCHIVE_START, X["era5"], axis=0)
    scale = implied_capacity(solar, X["radiation_mean"], dates)
    daylight = sun.max(axis=1) > -0.05  # a little before sunrise and after sunset
    target = solar / scale
    usable = daylight & target.notna() & X.notna().all(axis=1)
    light = walk_forward(X, target, usable, dates, months, predict_rows=daylight).clip(lower=0)
    out = pd.Series(0.0, index=rows.index[dates >= months[0]])
    out[light.index] = light * scale[light.index]
    out[light.index[X.loc[light.index].isna().any(axis=1)]] = np.nan
    return out
