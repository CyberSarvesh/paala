# Paala

Paala predicts which fields in a village will freeze tonight, then decides which ones the village's only pump should save.

Winter Hacks entry. Plan: `PAALA_BATTLE_PLAN.md`. Work orders: `crew/orders/`. Reports: `crew/reports/`.

Field boundaries, crops, values and farmer names are illustrative, not surveyed.

## Run the tests

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest
```
