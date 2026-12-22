# GB battery dispatch

Forecast Great Britain's wind and solar output a day ahead, use those forecasts to predict
power prices, then schedule a battery on the predicted prices. The final result will be the
share of the perfect-foresight profit that the forecasts capture.

**Status:** in progress. The data is cleaned, the test period is fixed, and the wind,
solar and price forecasts and the battery schedules are built, and every choice is frozen in
`frozen_choices.json`. The single test run is next. No model has been run on the test period.

| Validation year, MAE | NESO | Model | Average of the two |
|---|---|---|---|
| Wind, all hours | 1,059 MW | 1,104 MW | **964 MW** |
| Solar, daylight | 650 MW | 562 MW | **522 MW** |

The wind model does not beat NESO's forecast on its own; the average does. The solar model does, but
most of its gain is removing a bias in NESO's forecast: rescaling that forecast by its own recent
error already gives 589 MW. The solar average uses the rescaled forecast.

| Validation year | Price MAE, £/MWh | Daily spread captured |
|---|---|---|
| Mean of the last seven days | 23.68 | 75% |
| LightGBM without wind and solar forecasts | 19.31 | 77% |
| LightGBM with demand, wind and solar forecasts | **15.70** | **82%** |

The wind forecast brings the gain; solar adds nothing, because it is already taken off the demand
forecast. The price is the APX market index, a stand-in for the day-ahead auction. "Spread captured"
compares the forecast's four dearest and four cheapest half hours of each day with the best possible.

| Validation year, 1 MW / 2 MWh battery | Profit, £ | Share of the best possible |
|---|---|---|
| Fixed daily schedule | 14,651 | 39.7% |
| Mean of the last seven days | 22,725 | 61.5% |
| **The price forecast** | **25,759** | **69.8%** (95% interval 65.7% to 74.1%) |
| Perfect foresight | 36,922 | 100% |

The battery is scheduled one day at a time by a mixed-integer programme, settled at actual prices, with
90% round-trip efficiency, at most two cycles a day and an assumed £10/MWh degradation cost. It only
trades energy, so these profits are not comparable with published battery revenues.

Every forecast uses only data published by 08:30 UTC the day before delivery, and is scored
against the forecast NESO had published by the same time.

## Notebooks

| | Notebook | Contents |
|---|---|---|
| 01 | `01_data_and_definitions` | downloads, what each series measures, the benchmarks at the cut-off |
| 02 | `02_clean_table_and_split` | train, validation and test periods, data faults, one half-hourly table |
| 03 | `03_wind_forecast` | weather points from wind farm locations, archived weather forecasts at the cut-off, LightGBM against `WINDFOR` |
| 04 | `04_solar_forecast` | radiation forecasts at solar farm locations, a capacity figure that lagged, LightGBM against NESO, intervals for wind |
| 05 | `05_price_forecast` | what moves the price, baselines that were known at the cut-off, LightGBM with and without wind and solar, intervals |
| 06 | `06_battery` | the battery as a MILP, hand-worked checks, capture rates of five strategies, frozen choices |

## Running

```
uv sync
uv run jupyter lab
```

Notebooks 01 to 04 download everything they need, with no API keys. NESO's solar forecast archive is
about 4 GB to download, cut to under 1 MB as it goes, and the server can be slow.

Notebook 05 also needs the demand forecasts from
[gb-demand-forecast](https://github.com/ansingh16/gb-demand-forecast), built in a folder next to this one.

## Data

- [Elexon Insights](https://developer.data.elexon.co.uk): market index price, wind output, wind forecasts
- [NESO Data Portal](https://www.neso.energy/data-portal): wind curtailment volumes and embedded solar
  forecasts, under the [NESO Open Data Licence](https://www.neso.energy/data-portal/ngeso-open-licence)
- [Sheffield Solar PV_Live](https://www.solar.sheffield.ac.uk/pvlive/): solar output estimates, CC BY 4.0
- [Open-Meteo](https://open-meteo.com): archived ECMWF and GFS forecasts and ERA5 reanalysis, CC BY 4.0
  (ERA5 contains modified Copernicus Climate Change Service information)
- [Renewable Energy Planning Database](https://www.gov.uk/government/publications/renewable-energy-planning-database-quarterly-extract):
  wind and solar farm locations and sizes, Open Government Licence v3.0
