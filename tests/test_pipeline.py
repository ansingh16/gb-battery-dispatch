"""The whole pipeline on made-up data: spoil what came out after a cut-off, and earlier forecasts must not move."""

from functools import partial

import numpy as np
import pandas as pd
import pytest
from conftest import half_hours

from gb_battery import battery, pipeline, price, solar, wind
from gb_battery.backtest import walk_forward

DAY = pd.Timestamp("2024-05-02")
START, END = pd.Timestamp("2024-04-25"), pd.Timestamp("2024-05-06")
WRONG = 1e6


def made_up_data():
    rng = np.random.default_rng(0)
    dates = half_hours("2023-09-01", "2024-05-10")
    n, hour = len(dates), dates.index.hour + dates.index.minute / 60
    light = np.clip(np.sin((hour - 6) / 12 * np.pi), 0, None)
    available = rng.uniform(1_000, 15_000, n)
    table = pd.DataFrame({
        "date": dates, "price": 80 + 20 * np.sin(hour) + rng.normal(0, 10, n), "wind_available": available,
        "wind_filled": False, "wind_capacity": 20_000.0, "wind_benchmark": available + rng.normal(0, 800, n),
        "solar": 8_000 * light * rng.uniform(0.3, 1, n), "solar_benchmark": 8_000 * light * rng.uniform(0.3, 1, n)})
    demand = pd.Series(rng.uniform(20_000, 40_000, n), index=dates.index)
    times = pd.date_range(dates.index[0].floor("D"), dates.index[-1] + pd.Timedelta(hours=2), freq="h", name="time")
    weather = {}
    for source in ["forecast", "era5"]:
        parts = [pd.DataFrame({"time": times, "point": p, "wind_speed_100m": rng.uniform(2, 20, len(times)),
                               "wind_direction_100m": rng.uniform(0, 360, len(times)),
                               "shortwave_radiation": rng.uniform(100, 800, len(times)),
                               "direct_radiation": rng.uniform(50, 400, len(times)),
                               "temperature_2m": rng.uniform(0, 20, len(times))}) for p in [0, 1]]
        weather[source] = pd.concat(parts, ignore_index=True)
    return table, demand, weather


def spoil(table, demand, weather):
    """Overwrite whatever could not be known at 08:30 UTC on the day before DAY."""
    table, demand = table.copy(), demand.copy()
    cut_off = (DAY - pd.Timedelta(days=1)).tz_localize("UTC") + pd.Timedelta(hours=8)
    end_of_day = table.index[table["date"] == DAY][-1] + pd.Timedelta(minutes=30)
    table.loc[table.index >= cut_off, "price"] = WRONG
    table.loc[table["date"] > DAY - pd.Timedelta(days=2), ["wind_available", "solar"]] = WRONG
    table.loc[table["date"] > DAY, ["wind_benchmark", "solar_benchmark", "wind_capacity"]] = WRONG
    demand[table["date"] > DAY] = WRONG
    # reanalysis is what happened, so it must not be read at all once archived forecasts exist
    last = {"forecast": end_of_day, "era5": pd.Timestamp("2024-03-08", tz="UTC")}
    spoiled = {}
    for source, frame in weather.items():
        spoiled[source] = frame.copy()
        spoiled[source].loc[frame["time"] > last[source], frame.columns.drop(["time", "point"])] = WRONG
    return table, demand, spoiled


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Runs the pipeline on files in a temporary folder, with small models."""
    for module in [pipeline, wind, solar]:
        monkeypatch.setattr(module, "RAW", tmp_path)
    for name in ["PROCESSED", "DEMAND"]:
        monkeypatch.setattr(pipeline, name, tmp_path)
    for module, name in [(wind, "WIND_HISTORY"), (solar, "SOLAR_HISTORY"), (price, "PRICE_HISTORY")]:
        monkeypatch.setattr(module, name, pd.Timestamp("2023-09-01"))
    small = dict(n_estimators=15, learning_rate=0.3, min_child_samples=20, verbose=-1, random_state=0, n_jobs=1)
    for module in [wind, solar, price]:
        monkeypatch.setattr(module, "walk_forward", partial(walk_forward, params=small))
    farms = pd.DataFrame({"x": [0, 100_000], "y": [0, 0], "mw": [100, 300],
                          "operational": pd.to_datetime(["2020-01-01", "2021-01-01"])})
    monkeypatch.setattr(wind, "read_farms", lambda: farms)
    pd.DataFrame({"point": [0, 1], "x": [0, 100_000], "y": [0, 0]}).to_csv(tmp_path / "wind_points.csv")
    pd.DataFrame({"point": [0, 1], "lat": [51.5, 53.0], "lon": [0.0, -2.0], "weight": [0.6, 0.4]}).to_csv(
        tmp_path / "solar_points.csv")

    def write_and_run(table, demand, weather):
        table.to_parquet(tmp_path / "half_hourly.parquet")
        n = len(demand)
        demand.iloc[: n - 480].to_frame("demand_forecast").to_parquet(tmp_path / "demand_forecast_oos.parquet")
        demand.rename_axis("start_utc").iloc[: n - 240].reset_index(name="point").to_parquet(
            tmp_path / "test_forecasts.parquet")
        demand.iloc[n - 300 :].to_frame("demand_forecast").to_parquet(
            tmp_path / "demand_forecast_ext_2026-11.parquet")
        for kind in ["wind", "solar"]:
            early = weather["forecast"]["time"] < "2024-04-15"
            weather["forecast"][early].to_parquet(tmp_path / f"{kind}_points_ifs_day2.parquet")
            weather["forecast"][~early].to_parquet(tmp_path / f"{kind}_points_ifs_day2_test.parquet")
            weather["era5"].to_parquet(tmp_path / f"{kind}_points_era5.parquet")
        return pipeline.run(START, END)[0]

    return write_and_run


def test_nothing_published_after_the_cut_off_moves_a_forecast(run):
    data = made_up_data()
    clean, spoiled = run(*data), run(*spoil(*data))
    known = clean["date"] <= DAY
    assert clean.loc[known, ["wind_model", "solar_model", "price_forecast"]].notna().all().all()
    pd.testing.assert_frame_equal(spoiled[known], clean[known])
    later = clean["date"] == DAY + pd.Timedelta(days=2)
    for column in ["wind_model", "solar_model", "price_forecast"]:
        assert not np.allclose(spoiled.loc[later, column], clean.loc[later, column])  # the spoiling is noticed


def test_loaded_data_stops_at_the_end_date(run):
    run(*made_up_data())
    table, demand, weather = pipeline.load(END)
    assert table["date"].max() == END - pd.Timedelta(days=1)
    assert demand.index.max() == table.index.max()
    for kind in weather.values():
        assert all(frame["time"].max() < END.tz_localize("UTC") for frame in kind.values())


def test_the_fixed_schedule_uses_training_prices_only():
    dates = half_hours("2024-11-01", "2024-12-31")
    table = pd.DataFrame({"date": dates, "price": np.arange(len(dates), dtype=float)})
    spoiled = table.assign(price=table["price"].where(dates < "2024-12-01", WRONG))
    pd.testing.assert_series_equal(battery.fixed_prices(spoiled), battery.fixed_prices(table))
