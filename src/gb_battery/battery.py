"""The battery: the best schedule for a day of prices, and what a schedule earns at actual prices."""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import diags, eye, hstack, vstack

from .config import BATTERY, PRICE_TRAIN_FROM, STRATEGIES, VALIDATION_START
from .periods import slots

STEP = 0.5  # hours in a settlement period


def schedule(prices, battery=BATTERY, degradation=None, integer=True):
    """Best charge (c) and discharge (d) in MW for one day of half-hourly prices; returns c, d, stored energy.

    A switch per half hour stops the battery charging and discharging at once when prices are below zero.
    """
    p = np.asarray(prices, dtype=float)
    T = len(p)
    power, energy = battery["power_mw"], battery["energy_mwh"]
    eta = np.sqrt(battery["round_trip"])
    wear = battery["degradation_per_mwh"] if degradation is None else degradation
    # variables, in order: c (T), d (T), stored (T), switch (T); milp minimises, so profit is negated
    cost = np.concatenate([STEP * p, -STEP * p + STEP * wear, np.zeros(T), np.zeros(T)])
    zero, ident = diags(np.zeros(T)), eye(T)
    storage = hstack([-STEP * eta * ident, STEP / eta * ident, ident - eye(T, k=-1), zero])
    start = np.zeros(T)
    start[0] = battery["start_mwh"]
    switches = vstack([hstack([ident, zero, zero, -power * ident]), hstack([zero, ident, zero, power * ident])])
    cycles = np.concatenate([np.zeros(T), np.full(T, STEP / eta), np.zeros(2 * T)])[None, :]
    constraints = [LinearConstraint(storage, start, start),
                   LinearConstraint(switches, -np.inf, np.concatenate([np.zeros(T), np.full(T, power)])),
                   LinearConstraint(cycles, -np.inf, battery["cycles_per_day"] * energy)]
    lower = np.zeros(4 * T)
    upper = np.concatenate([np.full(2 * T, power), np.full(T, energy), np.ones(T)])
    lower[3 * T - 1] = upper[3 * T - 1] = battery["start_mwh"]  # end the day as it started
    result = milp(cost, constraints=constraints, bounds=Bounds(lower, upper),
                  integrality=np.concatenate([np.zeros(3 * T), np.full(T, int(integer))]))
    if not result.success:
        raise RuntimeError(result.message)
    return result.x[:T], result.x[T:2 * T], result.x[2 * T:3 * T]


def settle(c, d, prices, degradation=BATTERY["degradation_per_mwh"]):
    """Profit in £ of a schedule at the given prices, after degradation."""
    prices = np.asarray(prices, dtype=float)
    return float(STEP * (prices * (d - c)).sum() - STEP * degradation * d.sum())


def fixed_prices(table):
    """Mean price of each clock half hour over the training period, for the fixed daily schedule."""
    history = table[(table["date"] >= PRICE_TRAIN_FROM) & (table["date"] < VALIDATION_START)]
    return history.groupby(slots(history.index))["price"].mean()


def dispatch(table, plans, battery=BATTERY, planning=None, strategies=STRATEGIES):
    """Daily profit at actual prices, and the schedules, of each strategy on days with every price."""
    planning = planning or battery["planning_degradation_per_mwh"]
    rows = table.loc[plans.index, ["date", "price"]].join(plans)
    if "fixed" in strategies.values():
        rows["fixed"] = slots(rows.index).map(fixed_prices(table))
    complete = rows["price"].notna().groupby(rows["date"]).transform("all")
    profit, schedules = {}, {}
    for name, column in strategies.items():
        profit[name], parts = {}, []
        for day, part in rows[complete].groupby("date"):
            c, d, s = schedule(part[column].ffill().bfill(), battery, planning[name])
            profit[name][day] = settle(c, d, part["price"], battery["degradation_per_mwh"])
            parts.append(pd.DataFrame({"charge": c, "discharge": d, "stored": s}, index=part.index))
        schedules[name] = pd.concat(parts)
    return pd.DataFrame(profit), schedules
