# GB battery dispatch

Forecast Great Britain's wind and solar output a day ahead, use those forecasts to predict
power prices, then schedule a battery on the predicted prices. The final result will be the
share of the perfect-foresight profit that the forecasts capture.

**Status:** in progress. The data is cleaned, the test period is fixed and the wind forecast is
built. On the validation year it does not beat NESO's forecast on its own (MAE 1,104 MW against
1,059), but the average of the two does (964 MW). The test period has not been touched.

Every forecast uses only data published by 08:30 UTC the day before delivery, and is scored
against the forecast NESO had published by the same time.

## Notebooks

| | Notebook | Contents |
|---|---|---|
| 01 | `01_data_and_definitions` | downloads, what each series measures, the benchmarks at the cut-off |
| 02 | `02_clean_table_and_split` | train, validation and test periods, data faults, one half-hourly table |
| 03 | `03_wind_forecast` | weather points from wind farm locations, archived weather forecasts at the cut-off, LightGBM against `WINDFOR` |

## Running

```
uv sync
uv run jupyter lab
```

Notebooks 01 and 03 download everything they need, with no API keys. NESO's solar forecast archive is
about 4 GB to download, cut to under 1 MB as it goes, and the server can be slow.

## Data

- [Elexon Insights](https://developer.data.elexon.co.uk): market index price, wind output, wind forecasts
- [NESO Data Portal](https://www.neso.energy/data-portal): wind curtailment volumes and embedded solar
  forecasts, under the [NESO Open Data Licence](https://www.neso.energy/data-portal/ngeso-open-licence)
- [Sheffield Solar PV_Live](https://www.solar.sheffield.ac.uk/pvlive/): solar output estimates, CC BY 4.0
- [Open-Meteo](https://open-meteo.com): archived ECMWF and GFS forecasts and ERA5 reanalysis, CC BY 4.0
  (ERA5 contains modified Copernicus Climate Change Service information)
- [Renewable Energy Planning Database](https://www.gov.uk/government/publications/renewable-energy-planning-database-quarterly-extract):
  wind farm locations and sizes, Open Government Licence v3.0
