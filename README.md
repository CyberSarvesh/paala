# Paala

Paala predicts which fields in a village will freeze tonight, then decides which ones the village's only pump should save.

Winter Hacks entry. Plan: `PAALA_BATTLE_PLAN.md`. Work orders: `crew/orders/`. Reports: `crew/reports/`.

Field boundaries, crops, values and farmer names are illustrative, not surveyed.

The pump planner finds the best set among fields at risk (damage chance 10% or more), for the numbers it is given.
The NASA ECOSTRESS check (small sample) did not confirm the field-scale cold-pooling pattern; see `crew/reports/WO-04.md`.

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
