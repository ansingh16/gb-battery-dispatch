"""Monthly refits that only see rows up to two days before each month."""

import lightgbm as lgb
import pandas as pd

from .config import PARAMS


def fit_window(dates, month):
    """Rows a model refitted for this month may be trained on."""
    return dates <= month - pd.Timedelta(days=2)


def month_rows(dates, month):
    return (dates >= month) & (dates < month + pd.offsets.MonthBegin(1))


def walk_forward(X, target, usable, dates, months, predict_rows=None, params=PARAMS):
    """Refit at the start of each month (absolute loss) and predict that month."""
    out = []
    for month in months:
        fit_rows = usable & fit_window(dates, month)
        model = lgb.LGBMRegressor(objective="l1", **params).fit(X[fit_rows], target[fit_rows])
        rows = month_rows(dates, month)
        if predict_rows is not None:
            rows &= predict_rows
        out.append(pd.Series(model.predict(X[rows]), index=X.index[rows]))
    return pd.concat(out)
