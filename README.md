# Paala

**Try it: https://main.d3a55xkl9cbkz7.amplifyapp.com**

It is a frost night in a village in Rajasthan. 24 farmers share one pump. Water can save Jagdish's potatoes, but only if his turn comes before the coldest hours. So does he sleep, or stand in his field and wait? And if the power fails while he is asleep, who tells him his time has changed?

Paala tells each farmer one thing, in spoken Hindi: your turn is at 1:49, or cover your crop, or sleep well. When someone reports a power cut, it plans the whole night again and moves every farmer's time.

It does this by predicting which fields will freeze tonight, then working out which ones the village's only pump can save.

Jagdish is a made-up name and the frost night is simulated. The problem is real: in January 2023 a farmer in Sikar district told [Gaon Connection](https://www.gaonconnection.com/english/rajasthan-coldwave-climate-change-agriculture-farmer-mustard-oilseed-production-price-hike-business-51585/) that the power sometimes stops six minutes after it comes on. In Ganganagar, where farmers water at night, villagers have died of snakebite on the way, [Mongabay India](https://india.mongabay.com/2022/12/energy-transition-offers-a-ray-of-hope-to-farmers-struggling-in-chilling-winter/) reported. Neither source is connected to Paala.

## The three pages

| Page | What it is for |
|---|---|
| `index.html` | One farmer's night as a short story. You cut the power, and see what it does to him and to a neighbour who loses her turn |
| `farmer.html` | What a farmer opens on a phone: the answer in Hindi, the voice, and an alarm that moves when the turn moves |
| `village.html` | All 24 plots, the pump's night, and why each plot was chosen |

The farmer's page is a web page. It does not send SMS or notifications, and Paala cannot detect a power cut by itself: in the demo, you report it with a button. An open page asks for a newer plan every minute. The alarm rings only while the page is open, so the phone must stay on and charging. With no live service, the story and the practice night use a saved copy of the plan and say so on screen.

## About this project

Winter Hacks entry. Plan: `PAALA_BATTLE_PLAN.md`. Work orders: `crew/orders/`. Reports: `crew/reports/`.

Plot outlines were traced by eye from a satellite photo and are not surveyed. Crops, values and farmer names are invented.

**Terrain effect: assumption, not confirmed by our satellite test.** On 5 held-out ECOSTRESS nights the model's median rank correlation was 0.00; raw elevation scored 0.14. See `crew/reports/WO-04.md`.

The 24 plots sit round an assumed pump position. With them this close, the terrain effect separates them by only about 0.15 °C.

The pump planner maximises expected crop value saved, among fields with a damage chance of 10% or more, using the same forecast-error assumption the simulation scores with. All crop values are made up.

The frost of January 2023 was not caught: station air temperatures fell to 0 °C or below on 4 station-nights and neither the archived forecast nor our bias correction predicted any of them. See `crew/reports/truth-check.md`.

## How it runs on AWS

Everything is in one template, [`backend/template.yaml`](backend/template.yaml), for the Mumbai region (`ap-south-1`). There are no servers to run.

```mermaid
flowchart LR
  subgraph evening["Every hour, 3 PM to 11 PM"]
    EB[EventBridge Scheduler] --> SF[Step Functions]
    SF --> F[Lambda: fetch forecast] --> M[Lambda: frost model] --> P[Lambda: plan the pump]
    F & M & P -. on failure .-> ST[Lambda: mark last plan stale]
  end
  OM[Open-Meteo] --> F
  F --> S3[(S3)]
  P --> DB[(DynamoDB)]
  ST --> DB
  subgraph people["Any time"]
    W[Map and farmer page on Amplify] --> GW[API Gateway] --> A[Lambda: plan, field, power cut]
  end
  A <--> DB
  A --> PO[Polly, Hindi voice] --> S3
  LOC[Amazon Location satellite tiles] --> W
```

| Service | Why it is here |
|---|---|
| EventBridge Scheduler | Starts the pipeline each hour from 15:00 to 23:00 India time, so the plan follows the latest forecast |
| Step Functions | Retries a failed forecast after 30, 60 and 120 seconds. If it still fails, the last good plan stays up, marked stale |
| Lambda | Runs the frost model and the pump planner. Each power cut is replanned by its own request |
| DynamoDB | Keeps every version of every plan, so a farmer can be told what changed |
| API Gateway | Three public routes, with a rate limit that protects the budget |
| Polly and S3 | Speaks each Hindi message once, then reuses the saved clip |
| Amazon Location, Amplify | Satellite map, website hosting |

### What happens with more villages

A cold night hits a whole district at once, and one power failure reaches many villages in the same minute.

- **Villages do not share data.** Each has its own DynamoDB key (`VILLAGE#id`), and the API Lambda keeps no state between requests, so replans for different villages run side by side ([`store.py`](backend/paala_api/store.py)).
- **Two changes at the same moment cannot overwrite each other.** A plan version is written only if that version does not exist yet. The loser reloads and replans ([`service.py`](backend/paala_api/service.py)).
- **The same power cut sent twice is applied once**, so the website can safely try again when the service is busy ([`data.js`](web/src/data.js)).
- **Visitor copies delete themselves** after a day, using a DynamoDB expiry time.

[`backend/load_test.py`](backend/load_test.py) cuts the power in up to 500 simulated villages, checks every new plan, and reports how long each took:

```powershell
.venv\Scripts\python backend\load_test.py https://YOUR-API.execute-api.ap-south-1.amazonaws.com
```

Limits today:

- Only one village, Kotputli, gets the hourly real forecast. Another village needs its plots traced and its own schedule.
- The planner handles at most 24 plots for each pump. It finds the exact best order, and that work doubles with each extra plot.
- The public API accepts 10 requests a second, with bursts of 20. This is our own cap, to protect the budget.
- The AWS account used here can run only 10 Lambdas at once. That limit, not the planner, is what the load test reached.

Load test on AWS, 20 December 2026 (`--at-once 5`, then 8 a second, no retries):

| Simulated villages | Replanned correctly | Refused (HTTP 503) | Wrong plans | Typical time for a new plan |
|---|---|---|---|---|
| 200 | 197 | 3 | 0 | 169 ms (95% within 3.2 s, slowest 21 s) |

CloudWatch shows 3 Lambda throttles and a peak of 10 running at once in the same minute. The website tries again when it is refused.

## Run the tests

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pytest
```

## Run the website

```powershell
npm --prefix web install
npm --prefix web run dev
```
