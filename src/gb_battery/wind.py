"""Available wind (metered plus curtailed) from archived ECMWF forecasts at wind farm locations."""

import numpy as np
import pandas as pd
from pyproj import Transformer

from .backtest import walk_forward
from .config import ARCHIVE_START, RAW, WIND_HISTORY

DOGGER_BANK = (1.92, 54.75)  # longitude, latitude; REPD has Dogger Bank A & B 135 km too far north


def read_farms(path=RAW / "repd_q3_2026.csv", min_mw=50):
    """Operating GB wind farms of at least min_mw, on the British National Grid."""
    repd = pd.read_csv(path, encoding="latin-1", low_memory=False)
    wind = repd["Technology Type"].isin(["Wind Onshore", "Wind Offshore"])
    farms = repd[wind & (repd["Country"] != "Northern Ireland")].copy()
    farms["mw"] = pd.to_numeric(farms["Installed Capacity (MWelec)"], errors="coerce")
    farms["operational"] = pd.to_datetime(farms["Operational"], dayfirst=True, errors="coerce")
    for axis in ["X", "Y"]:
        text = farms[f"{axis}-coordinate"].astype(str).str.replace(",", "")
        farms[axis.lower()] = pd.to_numeric(text, errors="coerce").astype(float)
    dogger = farms["Site Name"].str.startswith("Dogger Bank A & B")
    to_grid = Transformer.from_crs("EPSG:4326", "EPSG:27700", always_xy=True)
    farms.loc[dogger, "x"], farms.loc[dogger, "y"] = to_grid.transform(*DOGGER_BANK)
    return farms[(farms["mw"] >= min_mw) & farms[["x", "y", "operational"]].notna().all(axis=1)]


def capacity_weights(farms, points, days):
    """Share of the capacity operating on each day that lies nearest to each weather point."""
    points = points.sort_index()
    distance = ((farms[["x", "y"]].to_numpy()[:, None, :] - points[["x", "y"]].to_numpy()[None]) ** 2).sum(axis=2)
    nearest = points.index.to_numpy()[distance.argmin(axis=1)]
    weights = pd.DataFrame({p: [farms.loc[(nearest == p) & (farms["operational"] <= d), "mw"].sum() for d in days]
                            for p in points.index}, index=days)
    return weights.div(weights.sum(axis=1), axis=0)


def wind_inputs(raw, dates, weights):
    """Speed and direction at each half hour's midpoint, by point and weighted by capacity."""
    index = dates.index
    hourly = raw.pivot(index="time", columns="point", values="wind_speed_100m")
    radians = np.deg2rad(raw.pivot(index="time", columns="point", values="wind_direction_100m"))
    # On GMT days the next hour, 00:00 UTC, needs a run published at about the cut-off: hold 23:00 instead.
    hold = (index.hour == 23) & (index.tz_convert("Europe/London").hour == 23)
    at = (index + pd.Timedelta(minutes=15)).where(~hold, index.floor("h"))
    parts = {}
    for name, frame in {"speed": hourly, "u": -hourly * np.sin(radians), "v": -hourly * np.cos(radians)}.items():
        dense = frame.reindex(frame.index.union(at.unique())).interpolate("time", limit=2, limit_area="inside")
        parts[name] = dense.reindex(at).set_axis(index)
    w = weights.reindex(dates).to_numpy()
    speed = parts["speed"]
    out = speed.add_prefix("speed_")
    out["speed_mean"] = (speed.to_numpy() * w).sum(axis=1)
    out["cube_mean"] = (np.minimum(speed.to_numpy(), 13) ** 3 * w).sum(axis=1)  # rated near 13 m/s
    out["u_mean"] = (parts["u"].to_numpy() * w).sum(axis=1)
    out["v_mean"] = (parts["v"].to_numpy() * w).sum(axis=1)
    out["speed_spread"] = speed.std(axis=1)
    out["hour"] = index.hour + index.minute / 60
    out["day_of_year"] = index.dayofyear
    return out


def forecast_wind(table, weather, months, farms=None, points=None):
    """Available wind in MW: LightGBM on the share of NESO's capacity, times that capacity."""
    farms = read_farms() if farms is None else farms
    points = pd.read_csv(RAW / "wind_points.csv").set_index("point") if points is None else points
    rows = table[table["date"] >= WIND_HISTORY]
    dates = rows["date"]
    weights = capacity_weights(farms, points, pd.date_range(dates.min(), dates.max()))
    X = {source: wind_inputs(raw, dates, weights) for source, raw in weather.items()}
    X = X["forecast"].where(dates >= ARCHIVE_START, X["era5"], axis=0)
    share = rows["wind_available"] / rows["wind_capacity"]
    complete = X.notna().all(axis=1)
    usable = ~rows["wind_filled"] & share.notna() & complete
    predicted = walk_forward(X, share, usable, dates, months, predict_rows=complete).clip(lower=0)
    return (predicted * rows["wind_capacity"]).reindex(rows.index[dates >= months[0]])
