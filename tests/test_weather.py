import numpy as np
import pandas as pd
import pytest
from conftest import half_hours

from gb_battery.solar import split_radiation, sun_height
from gb_battery.wind import capacity_weights, read_farms, wind_inputs


def raw_wind(first, last, speed, direction):
    times = pd.date_range(first, last, freq="h", tz="UTC")
    return pd.DataFrame({"time": times, "point": 0, "wind_speed_100m": speed(times), "wind_direction_100m": direction})


def test_wind_is_read_at_the_middle_of_the_half_hour_and_held_at_the_end_of_a_winter_day():
    dates = half_hours("2026-01-10", "2026-01-10")
    raw = raw_wind("2026-01-10", "2026-01-11 03:00", lambda t: np.arange(len(t), dtype=float), 270.0)
    X = wind_inputs(raw, dates, pd.DataFrame({0: 1.0}, index=[pd.Timestamp("2026-01-10")]))
    assert X["speed_0"].iloc[:2].tolist() == pytest.approx([0.25, 0.75])
    assert X["speed_0"].iloc[-2:].tolist() == [23.0, 23.0]  # midnight's value was not out in time
    np.testing.assert_allclose(X["u_mean"], X["speed_0"])  # a westerly blows towards the east
    np.testing.assert_allclose(X["v_mean"], 0, atol=1e-9)


def test_capacity_weights_follow_the_dates_farms_open():
    points = pd.DataFrame({"x": [0, 100_000], "y": [0, 0]}, index=[0, 1])
    farms = pd.DataFrame({"x": [1_000, 99_000], "y": [0, 0], "mw": [100, 300],
                          "operational": pd.to_datetime(["2020-01-01", "2024-06-01"])})
    weights = capacity_weights(farms, points, pd.to_datetime(["2024-05-31", "2024-06-01"]))
    assert weights.to_numpy().tolist() == [[1.0, 0.0], [0.25, 0.75]]


def test_dogger_bank_is_moved_to_its_real_site(tmp_path):
    header = "Technology Type,Country,Installed Capacity (MWelec),Operational,X-coordinate,Y-coordinate,Site Name"
    lines = ['Wind Offshore,England,2400,01/06/2025,"629,000","680,000",Dogger Bank A & B Wind Farm',
             "Wind Onshore,Northern Ireland,60,01/06/2015,300000,500000,Elsewhere",
             "Wind Onshore,Scotland,40,01/06/2015,300000,600000,Too small"]
    path = tmp_path / "repd.csv"
    path.write_text("\n".join([header, *lines]))
    farms = read_farms(path)
    assert len(farms) == 1
    assert farms["y"].iloc[0] == pytest.approx(545_000, abs=10_000)  # about 135 km south of the entry


def test_sun_height_at_noon_and_midnight():
    times = pd.DatetimeIndex(["2026-06-21 12:00", "2026-06-21 00:00", "2026-12-21 12:00"], tz="UTC")
    summer, midnight, winter = sun_height(times, 51.5, 0.0)
    assert summer == pytest.approx(np.cos(np.deg2rad(51.5 - 23.44)), abs=0.005)
    assert winter == pytest.approx(np.cos(np.deg2rad(51.5 + 23.44)), abs=0.005)
    assert midnight < 0


def test_radiation_is_the_mean_of_the_hour_before_its_label():
    dates = half_hours("2026-06-21", "2026-06-21")
    sun = pd.DataFrame({0: sun_height(dates.index + pd.Timedelta(minutes=15), 51.5, 0.0)}, index=dates.index)
    times = pd.date_range(dates.index[0].floor("h"), periods=26, freq="h")
    hourly = pd.DataFrame({0: np.arange(26.0) * 10}, index=times)
    half = split_radiation(hourly, sun)[0]
    ten, half_past = pd.Timestamp("2026-06-21 10:00", tz="UTC"), pd.Timestamp("2026-06-21 10:30", tz="UTC")
    assert (half[ten] + half[half_past]) / 2 == pytest.approx(hourly.loc[ten + pd.Timedelta(hours=1), 0])
    assert half[half_past] > half[ten]  # the sun is still climbing
