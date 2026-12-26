"""Rebuild every forecast and the battery schedules from the downloaded data.

    uv run python -m gb_battery.pipeline              the test period
    uv run python -m gb_battery.pipeline --validation the validation year

The notebooks download the data and build half_hourly.parquet. The demand forecasts come from the
gb-demand-forecast project, in a folder next to this one.
"""

import argparse

import pandas as pd

from .battery import dispatch
from .config import DEMAND, FIRST_OOS, PROCESSED, RAW, TEST_END, TEST_START, VALIDATION_START
from .evaluation import capture
from .periods import monthly
from .price import forecast_price, price_table
from .solar import forecast_solar
from .wind import forecast_wind


def load_demand():
    """The demand project's forecasts: before the test period, its published test file, then the last 13 days."""
    earlier = pd.read_parquet(PROCESSED / "demand_forecast_oos.parquet")["demand_forecast"]
    published = pd.read_parquet(DEMAND / "test_forecasts.parquet").set_index("start_utc")["point"]
    extension = pd.read_parquet(PROCESSED / "demand_forecast_ext_2026-11.parquet")["demand_forecast"]
    middle = published[published.index > earlier.index.max()]
    return pd.concat([earlier, middle, extension[extension.index > published.index.max()]]).sort_index()


def load(end):
    """The half-hourly table, demand forecasts and raw weather, with nothing on or after the end date."""
    limit = pd.Timestamp(end).tz_localize("UTC")
    table = pd.read_parquet(PROCESSED / "half_hourly.parquet")
    table = table[table["date"] < end]
    demand = load_demand()
    weather = {}
    for kind in ["wind", "solar"]:
        archived = pd.concat([pd.read_parquet(RAW / f"{kind}_points_ifs_day2{part}.parquet")
                              for part in ["", "_test"]], ignore_index=True)
        era5 = pd.read_parquet(RAW / f"{kind}_points_era5.parquet")
        weather[kind] = {"forecast": archived[archived["time"] < limit], "era5": era5[era5["time"] < limit]}
    return table, demand[demand.index.isin(table.index)], weather


def run(start, end):
    """Out-of-sample forecasts from April 2024 to end, and each strategy's daily profit from start to end."""
    # The months before the test period are forecast from data cut at its start, as in the notebooks. Cutting later
    # fills one midnight radiation value, which moves solar on 30 November 2025 and the price fitted on it.
    parts = []
    for first, stop in [(FIRST_OOS, min(end, TEST_START)), (TEST_START, end)]:
        if first < stop:
            table, demand, weather = load(stop)
            months = monthly(first, stop)
            parts.append((forecast_wind(table, weather["wind"], months),
                          forecast_solar(table, weather["solar"], months)))
    wind, solar = (pd.concat(p) for p in zip(*parts, strict=True))
    X, dates = price_table(table, demand, wind, solar)
    price = forecast_price(table["price"], X, dates, monthly(FIRST_OOS, end))
    forecasts = pd.DataFrame({
        "date": dates[price.index], "wind_model": wind, "wind_input": X["wind"], "solar_model": solar,
        "solar_input": X["solar"], "price_forecast": price, "price_d2": X["price_d2"],
        "price_week_mean": X["price_slot7"]}).loc[price.index]
    plans = forecasts.loc[forecasts["date"] >= start, ["price_forecast", "price_d2", "price_week_mean"]]
    daily, _ = dispatch(table, plans)
    return forecasts, daily


def main():
    parser = argparse.ArgumentParser(description="Rebuild the forecasts and the battery schedules")
    parser.add_argument("--validation", action="store_true", help="the validation year, not the test period")
    start, end = (VALIDATION_START, TEST_START) if parser.parse_args().validation else (TEST_START, TEST_END)
    forecasts, daily = run(start, end)
    name = f"{start:%Y-%m}_to_{end - pd.Timedelta(days=1):%Y-%m}"
    forecasts.to_parquet(PROCESSED / f"pipeline_forecasts_{name}.parquet")
    daily.rename_axis("date").to_parquet(PROCESSED / f"pipeline_daily_profit_{name}.parquet")
    print(f"{len(daily)} days, 1 MW / 2 MWh")
    for strategy in daily:
        share, low, high = capture(daily[strategy], daily["perfect foresight"])
        print(f"{strategy:22s} £{daily[strategy].sum():>7,.0f}  {share:.1%} ({low:.1%} to {high:.1%})")


if __name__ == "__main__":
    main()
