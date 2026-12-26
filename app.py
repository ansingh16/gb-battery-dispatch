"""One page on the test run: pick a day, see the price forecast and what each schedule did with it.

    uv run --group app streamlit run app.py

Reads the files notebook 07 saves. It fits and schedules nothing.
"""

import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from gb_battery.config import PROCESSED, REPORTS

BLUE, ORANGE, BLACK = "#2a78d6", "#eb6834", "#222222"
NAMES = {
    "forecast": "the price forecast",
    "last seven days": "mean of the last seven days",
    "two days before": "two days before",
    "fixed daily schedule": "fixed daily schedule",
    "perfect foresight": "perfect foresight",
}

st.set_page_config(page_title="GB battery dispatch", layout="wide")


@st.cache_data
def load():
    forecasts = pd.read_parquet(PROCESSED / "test_run_forecasts.parquet")
    daily = pd.read_parquet(PROCESSED / "test_run_daily_profit.parquet")
    schedules = pd.read_parquet(PROCESSED / "test_run_schedules.parquet")
    return forecasts, daily, schedules


if not (PROCESSED / "test_run_schedules.parquet").exists():
    st.error("No saved results. Run notebooks 01 to 07 first.")
    st.stop()

metrics = json.loads((REPORTS / "test_metrics.json").read_text())
forecasts, daily, schedules = load()

st.title("Scheduling a battery on a day-ahead price forecast")
first, last = (pd.Timestamp(d) for d in metrics["period"])
st.markdown(
    f"A 1 MW / 2 MWh battery in Great Britain, {first:%B %Y} to {last:%B %Y}, scheduled with what was known at "
    "08:30 UTC the day before and settled at actual prices. The price is the APX market index, a stand-in for the "
    "day-ahead auction. Wholesale energy only."
)

battery = metrics["battery"]
columns = st.columns(4)
columns[0].metric("Share of the best possible profit", f"{battery['forecast']['capture rate']:.1%}")
columns[1].metric("Mean of the last seven days", f"{battery['last seven days']['capture rate']:.1%}")
columns[2].metric("Fixed daily schedule", f"{battery['fixed daily schedule']['capture rate']:.1%}")
columns[3].metric("Days scored", metrics["days_scored_battery"])

left, right = st.columns([1, 3])
with left:
    day = st.date_input(
        "Delivery day", value=daily["forecast"].idxmax().date(), min_value=first.date(), max_value=last.date()
    )
    strategy = st.selectbox("Schedule on", [n for n in NAMES if n != "perfect foresight"], format_func=NAMES.get)
    day = pd.Timestamp(day)
    if day not in daily.index:
        st.warning("This day has missing prices, so it was left out of every comparison.")
        st.stop()
    st.metric("Profit that day", f"£{daily.loc[day, strategy]:,.0f}")
    st.metric("Best possible", f"£{daily.loc[day, 'perfect foresight']:,.0f}")

rows = forecasts[forecasts["date"] == day]
clock = rows.index.tz_convert("Europe/London")
plan, best = (schedules.loc[name].loc[rows.index] for name in [strategy, "perfect foresight"])
fig = make_subplots(
    rows=2,
    cols=1,
    shared_xaxes=True,
    row_heights=[0.6, 0.4],
    vertical_spacing=0.08,
    subplot_titles=["Price, £/MWh", "Energy stored, MWh"],
)
for column, dash in [("price_q95", None), ("price_q05", "tonexty")]:
    fig.add_scatter(
        x=clock,
        y=rows[column],
        line={"width": 0},
        fill=dash,
        fillcolor="rgba(42,120,214,0.15)",
        name="90% interval",
        showlegend=dash is not None,
        hoverinfo="skip",
        row=1,
        col=1,
    )
fig.add_scatter(x=clock, y=rows["price"], name="actual price", line={"color": BLACK}, row=1, col=1)
fig.add_scatter(x=clock, y=rows["price_forecast"], name="price forecast", line={"color": BLUE}, row=1, col=1)
fig.add_scatter(
    x=clock, y=best["stored"], name="stored, perfect foresight", line={"color": BLACK, "dash": "dash"}, row=2, col=1
)
fig.add_scatter(x=clock, y=plan["stored"], name=f"stored, {NAMES[strategy]}", line={"color": ORANGE}, row=2, col=1)
fig.update_layout(
    height=560, margin={"t": 40, "b": 10}, hovermode="x unified", legend={"orientation": "h", "y": -0.1}
)
right.plotly_chart(fig, width="stretch")

st.subheader("Running total of profit")
total = go.Figure()
for name, colour in [
    ("perfect foresight", BLACK),
    ("forecast", BLUE),
    ("last seven days", ORANGE),
    ("fixed daily schedule", "#8a8a85"),
]:
    total.add_scatter(x=daily.index, y=daily[name].cumsum(), name=NAMES[name], line={"color": colour})
total.update_layout(height=340, margin={"t": 10, "b": 10}, yaxis_title="£", hovermode="x unified")
st.plotly_chart(total, width="stretch")
st.caption(
    "Assumptions: 90% round trip, at most two cycles a day, £10 of wear per MWh delivered, half full at the start and "
    "end of each day. Balancing, ancillary services and capacity payments are left out, so these profits are not "
    "comparable with published battery revenues."
)
