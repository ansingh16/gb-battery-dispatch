import pandas as pd
from conftest import half_hours

from gb_battery.config import FROZEN, TEST_END, TEST_START, VALIDATION_START
from gb_battery.periods import by_day, lookup, monthly, slots


def test_clock_change_days_have_46_and_50_half_hours():
    assert len(half_hours("2026-03-29", "2026-03-29")) == 46
    autumn = half_hours("2026-10-25", "2026-10-25")
    assert len(autumn) == 50
    assert slots(autumn.index).value_counts()[[2, 3]].tolist() == [2, 2]  # 01:00 and 01:30 come twice


def test_lookup_reads_the_same_clock_time_on_an_earlier_day(dates):
    value = pd.Series(range(len(dates)), index=dates.index, dtype=float)
    earlier = lookup(by_day(value, dates).shift(2), dates)
    noon = pd.Timestamp("2025-10-27 12:00", tz="UTC")  # GMT; two days before was BST, so 11:00 UTC
    assert earlier[noon] == value[pd.Timestamp("2025-10-25 11:00", tz="UTC")]


def test_months_stop_before_the_end():
    months = monthly(TEST_START, TEST_END)
    assert len(months) == 12 and months[0] == TEST_START and months[-1] == pd.Timestamp("2026-11-01")


def test_frozen_periods_do_not_overlap():
    assert pd.Timestamp(FROZEN["periods"]["train_to"]) < VALIDATION_START < TEST_START < TEST_END
    assert pd.Timestamp(FROZEN["periods"]["validation"][1]) < TEST_START
