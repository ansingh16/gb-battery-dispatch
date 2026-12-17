# GB battery dispatch

Forecast Great Britain's wind and solar output a day ahead, use those forecasts to predict
power prices, then schedule a battery on the predicted prices. The final result will be the
share of the perfect-foresight profit that the forecasts capture.

**Status:** in progress. Data and definitions are done; no models yet.

Every forecast uses only data published by 08:30 UTC the day before delivery, and is scored
against the forecast NESO had published by the same time.

## Notebooks

| | Notebook | Contents |
|---|---|---|
| 01 | `01_data_and_definitions` | downloads, what each series measures, the benchmarks at the cut-off |

## Running

```
uv sync
uv run jupyter lab
```

Notebook 01 downloads everything it needs, with no API keys. NESO's solar forecast archive is
about 4 GB to download, cut to under 1 MB as it goes, and the server can be slow.

## Data

- [Elexon Insights](https://developer.data.elexon.co.uk): market index price, wind output, wind forecasts
- [NESO Data Portal](https://www.neso.energy/data-portal): wind curtailment volumes and embedded solar
  forecasts, under the [NESO Open Data Licence](https://www.neso.energy/data-portal/ngeso-open-licence)
- [Sheffield Solar PV_Live](https://www.solar.sheffield.ac.uk/pvlive/): solar output estimates, CC BY 4.0
