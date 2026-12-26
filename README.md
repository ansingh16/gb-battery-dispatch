# GB battery dispatch

Forecast Great Britain's wind and solar output a day ahead, use those forecasts to predict power prices, then
schedule a battery on the predicted prices. The result is the share of the perfect-foresight profit that the
forecasts capture.

**The answer, on a held-out year (December 2025 to November 2026) with every choice fixed beforehand: 62.6%.** That is twice what a
fixed daily schedule earns (30.9%), but only 1.3 points more than repeating the average of the last seven days
(61.4%), a gap that cannot be told apart from zero (95% interval -2.4 to +5.1 points). On the validation year the
gap was 8 points.

| Battery of 1 MW / 2 MWh, 362 days | Profit, £ | Share of the best possible (95% interval) | On validation |
|---|---|---|---|
| Perfect foresight | 40,057 | 100% | 100% |
| **The price forecast** | **25,089** | **62.6%** (59.2 to 65.8) | 69.8% |
| Mean of the last seven days | 24,587 | 61.4% (57.3 to 65.1) | 61.5% |
| Same half hour two days before | 15,564 | 38.9% (33.7 to 43.7) | 32.8% |
| Fixed daily schedule | 12,359 | 30.9% (26.7 to 34.9) | 39.7% |

**Why it fell short.** Not because prices rose, which was my first explanation. They did, from £84/MWh in winter to £160 in autumn
2026, and the model ran £26.30 too low in autumn. But a schedule depends on the shape of the day: with the level put right, autumn
goes from 63.1% to 61.7%. What the forecast got wrong was that shape. Its autumn days were too flat (£74 from lowest to highest price,
against £121), and it timed them no better than the seven-day mean, which earned 70.2%. In the other three seasons it was ahead. This is a
reading after the fact, in notebook 08, not a tested cause.

![Profit by month and running total](reports/test_profit.png)

## Rules

- **One cut-off.** Every forecast is made as if at 08:30 UTC the day before delivery, and is scored against what NESO had published by
  the same time. Two inputs do not fully keep to it. Solar output (`PV_Live`) is a November 2026 revision of the figures available on the
  day, and NESO's wind capacity figure was often stamped 08:45.
- **One test run.** Models and battery settings were chosen on December 2024 to November 2025 and written to
  [`frozen_choices.json`](frozen_choices.json), pushed on 22 December 2026, before any forecast here was made or scored for the test
  period. Before that, notebook 01 had looked at NESO's own errors in 2026. Notebook 07 reads the file, first reproduces the
  validation results exactly, then runs the test period. No model or setting was changed afterwards.
- **Out-of-sample inputs only.** The price model is trained on wind, solar and demand forecasts, never on fitted or
  actual values. Models are refitted monthly.
- **The price is a stand-in.** It is the APX market index, not the day-ahead auction itself.

## Forecasts

| Mean absolute error | Benchmark | Validation: benchmark / model / average | Test: benchmark / model / average |
|---|---|---|---|
| Wind, MW | NESO `WINDFOR` | 1,059 / 1,104 / **964** | 972 / 1,147 / **960** |
| Solar in daylight, MW | NESO embedded forecast | 650 / 562 / **522** | 794 / **539** / 554 |
| Price, £/MWh | mean of the last seven days | 23.68 / **15.70** / - | 26.40 / **23.37** / - |

- **Wind does not beat NESO.** The model alone is 175 MW worse on the test year (118 to 233). Averaged with `WINDFOR` it is
  12 MW better, with an interval that includes zero (-42 to +20 MW).
- **Solar does,** by 255 MW (203 to 308). Part of that comes from the revised output data. NESO's forecast rescaled by its own last 28 days
  had the same help, and the model beats that by 184 MW (539 against 723). The average in the table is with the rescaled forecast.
- **Price beats the seven-day mean by £3.04/MWh** (1.43 to 4.68), down from £7.98 on validation. Bad days come in runs, and resampling four
  weeks at a time widens this to -0.5 to +6.4, so the lead is likely but not certain. The model's own intervals are too narrow: the 90%
  interval held 80.0% of prices.
- **What the price model uses.** On validation, adding the wind forecast cut the price error from £19.31 to £15.61. Solar added
  nothing, because it is already taken off National Demand. NESO's own wind and solar forecasts gave the same price error as mine (£15.69
  against £15.70).

## The battery

Each day is a mixed-integer programme solved with HiGHS: when to charge and discharge at the forecast prices, settled at
the actual ones. The battery is 90% efficient over a round trip, runs at most two cycles a day, starts and ends each day half
full, and pays an assumed £10 of wear per MWh delivered.

| Test year, other assumptions | Best possible, £ | Forecast | Seven-day mean |
|---|---|---|---|
| As above | 40,057 | 62.6% | 61.4% |
| No cost of wear | 51,068 | 69.4% | 67.6% |
| £20/MWh of wear | 31,557 | 55.3% | 49.3% |
| Round trip 85% | 34,184 | 58.1% | 53.5% |
| Round trip 95% | 46,701 | 66.9% | 65.8% |
| One cycle a day | 35,807 | 64.6% | 61.8% |

These rows are extras, run after the headline and without intervals. The intervals in the first table resample single days. With four-week
blocks the 62.6% runs from 57.8% to 66.5%, and the gap to the seven-day mean from -4.4 to +7.0 points.

## Problems caught and how they were fixed

| # | Problem | How it was caught | Fix | Effect | Notebook |
|---|---|---|---|---|---|
| 1 | Metered wind is what is left after NESO turns farms down, but `WINDFOR` forecasts what they could produce | The benchmark looked 1,368 MW too high in 2026 | Added the curtailed volumes back to the target | Bias of the benchmark +1,368 to -71 MW | 01 |
| 2 | `PV_Live` labels the end of each half hour, not the start | Compared error at each possible offset | Moved labels back 30 minutes | Error against NESO 373 to 266 MW | 01 |
| 3 | NESO's solar capacity figure ran 5 to 20% low for years | Training on more history made the bias worse, +352 MW | Capacity implied by the last 28 days of output and radiation | Bias +13 MW | 04 |
| 4 | An 88 MW gain over NESO's solar forecast looked like modelling skill | Rescaled NESO's forecast by its own recent error | Reported next to the model as a second benchmark | 61 of the 88 MW was bias that one line of arithmetic removes | 04 |
| 5 | "Same time yesterday" is a common price baseline, but most of yesterday is not known at 08:30 | Checked the time each input was published | Used two days before | Would have flattered the baseline by £3.69/MWh | 05 |
| 6 | An input for the change over two hours looked past midnight, into a forecast not yet made | Overwrote every later value and compared inputs | Kept it within the day; the check is now a unit test | Error £15.53 to £15.70/MWh, and solar's small apparent gain vanished | 05 |
| 7 | Refreshing the demand data for the last 13 days also changed forecasts already published | Compared old and new files | Kept the published file, used the refresh for the missing days only | Up to 1,452 MW of hindsight kept out of the test | 07 |
| 8 | The package gave 62.7% where the notebook gave 62.6% | Compared every forecast, not just the headline | One midnight radiation value was missing in one and zero in the other, on the last day before the test. The package now cuts its data where the notebooks did | Price forecasts that differed by up to £4.94/MWh are now the same | package |
| 9 | My first explanation of the test result, that prices rose too fast for the model, was wrong | Put the forecast's daily level right and scheduled again | Explanation replaced here and in notebook 07 | Autumn went from 63.1% to 61.7%, so the level had cost nothing | 08 |
| 10 | The tests missed six faults planted on purpose, such as actual wind fed to the price model | Broke the code and ran the tests | An end-to-end test on made-up data that overwrites everything after the cut-off, and four smaller tests | All six now make the tests fail | package |

## Package

`src/gb_battery` holds the chosen models and the battery, with 45 tests. CI runs Ruff and pytest on every push.

| Module | Contents |
|---|---|
| `periods` | local days of 46, 48 or 50 half hours, clock slots, lookups by day |
| `backtest` | monthly refits on data up to two days before each month |
| `wind`, `solar`, `price` | inputs and forecasts; error-based price intervals |
| `battery` | the daily schedule as a MILP, settlement, strategies |
| `evaluation` | errors, capture rates and bootstrap intervals, by day or by blocks of days |
| `pipeline` | rebuilds the test run, or the validation year with `--validation` |

The tests include seven schedules worked out by hand, clock-change days, and the timing rule: prices, forecasts and output
published after the cut-off are overwritten, and no input may change. One test does this to the whole pipeline.

## Running

```
uv sync
uv run jupyter lab                            # notebooks 01 to 08, in order
uv run python -m gb_battery.pipeline          # the same test run from the package, about 4 minutes
uv run pytest
uv run --group app streamlit run app.py       # one page to look at any test day
```

The notebooks download everything they need, with no API keys. NESO's solar forecast archive is about 4 GB to download, cut
to under 1 MB as it goes, and the server can be slow. Notebook 08 needs the validation run of the
package first (`uv run python -m gb_battery.pipeline --validation`). Notebooks 05 and 07 also need the demand forecasts from
[gb-demand-forecast](https://github.com/ansingh16/gb-demand-forecast), built in a folder next to this one. The last 13 days of
demand forecasts come from a rerun of that project on refreshed data, which is not in either repository.

## Notebooks

| | Notebook | Contents |
|---|---|---|
| 01 | `01_data_and_definitions` | downloads, what each series measures, the benchmarks at the cut-off |
| 02 | `02_clean_table_and_split` | train, validation and test periods, data faults, one half-hourly table |
| 03 | `03_wind_forecast` | weather points from wind farm locations, archived weather forecasts, LightGBM against `WINDFOR` |
| 04 | `04_solar_forecast` | radiation at solar farm locations, a capacity figure that lagged, LightGBM against NESO, intervals for wind |
| 05 | `05_price_forecast` | what moves the price, fair baselines, LightGBM with and without wind and solar, intervals |
| 06 | `06_battery` | the battery as a MILP, hand-worked checks, capture rates of five strategies, frozen choices |
| 07 | `07_test_run` | the single test run, results by season, other assumptions |
| 08 | `08_checks_after_the_test` | why it fell short, intervals from blocks of days, inputs that were not as at 08:30 |

## Limits

- One test year, and it held a large rise in prices. It is one sample of the market.
- The test period is now used. Anything these results suggest changing needs a later year to test on.
- Wholesale energy only: no balancing, ancillary services or capacity payments, so these profits are not comparable with
  published battery revenues. The battery is assumed not to move the price.
- Efficiency, the cycle limit and the cost of wear are assumptions. Each day stands alone, so nothing is carried overnight.
- The effect of using revised `PV_Live` output cannot be measured, because the first figures are not kept. Farm opening dates come from a
  2026 list. Two half hours on 9 May 2026 were settled at interpolated prices; without that day the result is 62.7%.

## Data

- [Elexon Insights](https://developer.data.elexon.co.uk): market index price, wind output, wind forecasts
- [NESO Data Portal](https://www.neso.energy/data-portal): wind curtailment volumes and embedded solar
  forecasts, under the [NESO Open Data Licence](https://www.neso.energy/data-portal/ngeso-open-licence)
- [Sheffield Solar PV_Live](https://www.solar.sheffield.ac.uk/pvlive/): solar output estimates, CC BY 4.0
- [Open-Meteo](https://open-meteo.com): archived ECMWF and GFS forecasts and ERA5 reanalysis, CC BY 4.0
  (ERA5 contains modified Copernicus Climate Change Service information)
- [Renewable Energy Planning Database](https://www.gov.uk/government/publications/renewable-energy-planning-database-quarterly-extract):
  wind and solar farm locations and sizes, Open Government Licence v3.0
