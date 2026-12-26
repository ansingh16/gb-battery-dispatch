"""Local days and clock half hours. Times are UTC starts; days are Europe/London days of 46, 48 or 50 half hours."""

import pandas as pd


def slots(index):
    """Local clock half hour, 0 to 47. The repeated autumn hour gets the same slots twice."""
    clock = index.tz_convert("Europe/London")
    return pd.Series(clock.hour * 2 + clock.minute // 30, index=index)


def by_day(series, dates):
    """One row per local day, one column per clock half hour (the repeated autumn hour is averaged)."""
    frame = pd.DataFrame({"date": dates.reindex(series.index), "slot": slots(series.index), "v": series})
    return frame.groupby(["date", "slot"])["v"].mean().unstack().asfreq("D")


def lookup(frame, dates):
    """Read a day-by-slot table back at each half hour in dates."""
    keys = pd.MultiIndex.from_arrays([dates, slots(dates.index)])
    return pd.Series(frame.stack(future_stack=True).reindex(keys).to_numpy(), index=dates.index)


def monthly(start, end):
    """First days of the months from start up to, not including, end."""
    return pd.date_range(start, pd.Timestamp(end) - pd.Timedelta(days=1), freq="MS")
