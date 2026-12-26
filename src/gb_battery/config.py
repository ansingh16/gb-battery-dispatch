"""Paths, dates and the choices frozen before the test run."""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"
DEMAND = ROOT.parent / "gb-demand-forecast" / "data" / "processed"  # the demand project
FROZEN = json.loads((ROOT / "frozen_choices.json").read_text())

VALIDATION_START = pd.Timestamp(FROZEN["periods"]["validation"][0])
TEST_START = pd.Timestamp(FROZEN["periods"]["test"][0])
TEST_END = pd.Timestamp(FROZEN["periods"]["test"][1]) + pd.Timedelta(days=1)  # first day after

ARCHIVE_START = pd.Timestamp("2024-03-08")  # first full day of archived weather forecasts
FIRST_OOS = pd.Timestamp("2024-04-01")  # first month with out-of-sample wind and solar forecasts
WIND_HISTORY = pd.Timestamp("2023-06-01")  # NESO's wind capacity figure was frozen before this
SOLAR_HISTORY = pd.Timestamp("2021-06-01")
PRICE_HISTORY = pd.Timestamp("2022-06-01")  # first demand forecast, needed for the lags
PRICE_TRAIN_FROM = pd.Timestamp(FROZEN["price"]["training_from"])

PARAMS = dict(n_estimators=600, learning_rate=0.03, num_leaves=31, min_child_samples=100, subsample=0.8,
              subsample_freq=1, colsample_bytree=0.8, verbose=-1, random_state=0)
INTERVAL_PARAMS = dict(n_estimators=150, learning_rate=0.03, num_leaves=7, min_child_samples=300,
                       subsample=0.8, subsample_freq=1, verbose=-1, random_state=0)
LEVELS = {0.5: (0.25, 0.75), 0.8: (0.1, 0.9), 0.9: (0.05, 0.95)}
QUANTILES = sorted(q for pair in LEVELS.values() for q in pair)

BATTERY = FROZEN["battery"]
STRATEGIES = FROZEN["strategies"]
