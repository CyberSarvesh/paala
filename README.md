# Paala

Paala predicts which fields in a village will freeze tonight, then decides which ones the village's only pump should save.

Winter Hacks entry. Plan: `PAALA_BATTLE_PLAN.md`. Work orders: `crew/orders/`. Reports: `crew/reports/`.

Plot outlines were traced by eye from a satellite photo and are not surveyed. Crops, values and farmer names are invented.

**Terrain effect: assumption, not confirmed by our satellite test.** On 5 held-out ECOSTRESS nights the model's median rank correlation was 0.00; raw elevation scored 0.14. See `crew/reports/WO-04.md`.

The 24 plots sit round an assumed pump position. With them this close, the terrain effect separates them by only about 0.15 °C.

The pump planner maximises expected crop value saved, among fields with a damage chance of 10% or more, using the same forecast-error assumption the simulation scores with. All crop values are made up.

The frost of January 2023 was not caught: station air temperatures fell to 0 °C or below on 4 station-nights and neither the archived forecast nor our bias correction predicted any of them. See `crew/reports/truth-check.md`.

## Run the tests

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest
```

## Run the map

```powershell
npm --prefix web install
npm --prefix web run dev
```
