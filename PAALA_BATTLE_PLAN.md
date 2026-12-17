# PAALA (पाला): Winter Hacks Battle Plan

**Claude directs. Kiro Crew builds. You decide, deploy and film.**

Plan start: Thu 17 Dec 2026, 18:00 IST. Our deadline: Sun 20 Dec, 20:00. Official deadline: Sun midnight.

---

## 0. The whole project on one screen

**One line:** Paala predicts which fields in a village will freeze tonight, then decides which ones the village's only pump should save.

**The hook (say this in the first 10 seconds of the video):**

> "Frost is coming. One pump, 24 fields, one night. Which field do you water first?
> The coldest one? **That is the wrong answer.**"

**Why it is wrong.** Watering buys a field only a few degrees. A field heading for -6°C is lost either way. A field heading for +1°C is safe either way. The pump should go where those few degrees *change the outcome*. Paala finds those fields.

We tested this rule on 500 made-up villages (24 fields, one pump, a 90-minute power cut):

| Watering order | Average crop value saved | Fields reached in time |
|---|---|---|
| Coldest field first | ₹12,700 | 3.6 |
| First come, first served | ₹27,000 | 5.4 |
| **Paala** | **₹72,000** | **8.8** |

> These are synthetic numbers that prove the logic, not real-world results. WO-09 replaces them with results from a real village. **Never show this table in the video as real data.**

**The three things that make it win**

1. **A surprising idea** a judge will repeat to someone else.
2. **A live disaster in the demo:** power fails at 11 PM and the whole plan rebuilds itself on screen.
3. **Proof:** a replay of the real January 2023 frost, checked against a NASA satellite.

**Who it is for:** Ramesh, a mustard farmer who shares one tubewell with 23 neighbours. At 5 PM he needs one answer: *is my field in danger, and when is my turn?*

---

## 1. Rules that can disqualify us

| Rule | What we do |
|---|---|
| Work must start after Thu 17 Dec, 8 AM | New repo today. Commit after every work order. Never rewrite history. |
| Repo history must match the event dates | Small, honest commits all four days |
| The video must show AWS | 20 seconds of real AWS screens, with a live run |
| Only submitted features count, and writeup-only features do not | If it is not in the video, it does not exist |
| Video under 3:00, on YouTube, public or unlisted, viewable signed out | Target 2:50. Test in a private window. |
| List the AI tools used | Claude and Kiro Crew, named in the writeup |
| Credit anything we did not write | `CREDITS.md`, updated with every library and dataset |
| Student verification is mandatory to be eligible | Confirm your Builder Center profile says *verified* |

Kiro is how we *build*. It does not count as the project *using* AWS. The product itself must run on AWS.

### Score map

| Judges look for | Our evidence |
|---|---|
| Idea and impact | "The coldest field is the wrong answer", plus a real farmer's reaction |
| Built on AWS | Scheduled pipeline running live every evening, and an event-driven replan |
| Design and usability | A farmer page with one answer and one play button |
| Execution | Live URL, tests passing, real forecast for tonight |
| Demo video | Hook, power cut, replay, proof |

---

## 2. How Claude and Kiro Crew work together

```
  YOU ──"next order"──▶ CLAUDE (director)
   ▲                      │ writes crew/orders/WO-xx.md
   │ approve / deploy      ▼
   │                   KIRO CREW (builders, in parallel)
   │                      │ code + tests + crew/reports/WO-xx.md
   └──"review WO-xx"── CLAUDE reads the diff ─▶ ACCEPT / FIX / CUT
```

**Read this first:** Claude in a chat cannot see your laptop or press buttons in Kiro Crew. **The GitHub repo is their shared memory, and you carry messages between them.** If your GitHub is connected to Claude, push and say "review WO-03". If not, paste the report and the diff.

### Who decides what

| Role | Owns | Never does |
|---|---|---|
| **Claude** | Order of work, contracts (section 5), accept or reject, cutting scope, story, script, writeup | Accept work without seeing test output |
| **Kiro Crew** | Writing code and tests inside its own folders, reporting honestly | Change a contract, deploy, push to `main`, invent data |
| **You** | Accounts, passwords, AWS deploys, spending, talking to farmers, the video, submitting | Let an agent type your credentials |

### What you type to Claude

| Say | Claude replies with |
|---|---|
| `Next order` | The next ready work orders, and which can run in parallel |
| `Review WO-xx` + link or paste | ACCEPT, FIX (max 3 exact changes) or CUT |
| `Blocked: <error>` | One diagnosis, one thing to try, one fallback |
| `Gate check` | Pass or fail against section 7, and what to cut |
| `Wild night` | The best wildcard to build next (section 8) |

### Prompt to start the Claude director chat

```text
You are the director of Paala. The attached PAALA_BATTLE_PLAN.md is the source of truth.
You do not write production code. You write work orders, review results, protect the
contracts in section 5, and cut scope to hit the gates in section 7.
For each review: check the "Done when" list line by line, demand real test output, and
reply ACCEPT, FIX (max 3 exact changes) or CUT.
Challenge me if I add scope after Saturday 18:00. Once a day, propose one idea
that would make a judge say "wait, show me that again".
Start by telling me which orders to launch now.
```

---

## 3. Set up Kiro Crew (30 to 45 minutes)

Kiro Crew is AWS's open-source workspace that runs several Kiro agents in parallel.

**macOS or Linux**

```bash
curl -fsSL https://download.crew.kiro.dev/cli.sh | sh
# install Kiro CLI from https://kiro.dev/cli/ and then:
kiro-cli login
kirocrew setup      # choose the paala repo as the workspace
kirocrew doctor     # must be clean
kirocrew gateway    # dashboard: http://localhost:5476
```

**Windows:** use the signed desktop installer from kiro.dev.

- Do **not** run `pip install kirocrew`. The official docs say Crew is not on PyPI and that the package with that name is a different project.
- Check your Kiro usage allowance before you start. Parallel agents use it faster.
- **If Crew is not working by 20:00 tonight, stop fixing it.** Use plain Kiro CLI or the IDE with the same agent files and run orders one at a time. The plan still works.

### The crew

Agents can share the same files, so **each one owns its folders and nobody else writes there.**

| Agent | Job | May write to |
|---|---|---|
| `frost-scientist` | Terrain, frost model, satellite check | `science/`, `data/`, `tests/science/` |
| `pump-planner` | Scheduler, simulation | `planner/`, `tests/planner/` |
| `cloud-builder` | AWS template, functions, API | `backend/`, `tests/backend/` |
| `map-maker` | 3D map, farmer page | `web/` |
| `truth-checker` | Tries to break everything. Cannot edit code. | `crew/reports/` |

### Agent file template: `.kiro/agents/frost-scientist.md`

WO-00 creates one like this for each row above, changing the name, description, paths and body.

```markdown
---
name: frost-scientist
description: Builds and tests terrain processing, the frost model and satellite validation
tools: ["read", "write", "shell", "web"]
permissions:
  rules:
    - capability: fs_write
      match: ["science/**", "data/**", "tests/science/**", "crew/reports/**"]
      effect: allow
    - capability: shell
      match: ["pytest *", "python *"]
      effect: allow
    - capability: shell
      match: ["git push*", "aws *", "sam deploy*", "rm -rf*"]
      effect: deny
resources:
  - file://PAALA_BATTLE_PLAN.md
---
You build the science for Paala. Read your work order and section 5 before coding.
Write the failing test first. Never invent data: if a download fails, report it.
Every constant you assume goes in config/assumptions.yaml with a source or "ASSUMPTION".
Finish by writing crew/reports/<order>.md using the report format in section 6.
```

### Prompt to launch orders in Crew

```text
Read PAALA_BATTLE_PLAN.md. Run work orders WO-02 and WO-03 in parallel:
use the frost-scientist agent for WO-02 and the pump-planner agent for WO-03.
Each stays inside its own folders and follows section 5 exactly.
When both finish, use the truth-checker agent to run every "Done when" check,
then show me the reports. Do not deploy or push.
```

---

## 4. How it works

```
 EventBridge Scheduler (15:00 daily, then hourly to 23:00)
          │
          ▼
 Step Functions: Fetch forecast ▶ Frost model ▶ Plan pump ▶ Make voice ▶ Publish
                   (Lambda)       (Lambda)     (Lambda)     (Polly)      │
                                                                         ▼
 S3: terrain, scenes, audio      DynamoDB: fields, plans, events ◀───────┘
                                        ▲
 API Gateway ▶ Lambda ──────────────────┘◀── "Power cut!" ▶ replan
          ▲
 Amplify: 3D map (control room) + farmer page
```

Region: `ap-south-1`. All infrastructure in one AWS SAM template.

**No language model decides anything.** A farmer needs the same answer twice. This also protects us: new AWS accounts sometimes have Bedrock blocked or at zero quota, and Paala does not need it.

### 4.1 Frost model

1. Take the hourly forecast for the village: temperature, cloud, wind.
2. **Stability** is how still and clear the night is, from 0 to 1. Cold air pools only on calm, clear nights.
3. **Height above nearby low ground** comes from 30 m terrain. Low fields get colder, high fields stay warmer.
4. The adjustments average to zero across the village, so we move the forecast's cold around and never invent extra cold.

```python
import numpy as np

def stability(cloud_pct, wind_ms, is_night):
    calm = np.exp(-(np.asarray(wind_ms) / 2.5) ** 2)
    return np.where(is_night, (1 - np.asarray(cloud_pct) / 100) * calm, 0.0)

def pooling_weight(height_m, h0=15.0):
    w = np.exp(-np.asarray(height_m, float) / h0)
    return w - np.nanmean(w)

def field_temps(t2m, stab, weight, amp=3.0):
    """rows = hours, columns = fields"""
    return np.asarray(t2m)[:, None] - amp * np.asarray(stab)[:, None] * np.asarray(weight)[None, :]
```

`2.5`, `15.0` and `3.0` are starting guesses. WO-04 tunes `h0` and `amp` on some satellite nights and tests them on others.

### 4.2 What watering is worth

```python
import math

def phi(z): return 0.5 * (1 + math.erf(z / math.sqrt(2)))

def p_damage(tmin, tcrit, sigma=1.6):
    return phi((tcrit - tmin) / sigma)

def benefit(value, tmin, tcrit, gain=2.0, sigma=1.6):
    return value * (p_damage(tmin, tcrit, sigma) - p_damage(tmin + gain, tcrit, sigma))
```

| Number | Value | Where it comes from |
|---|---|---|
| `sigma`, forecast error | 1.6°C | Published frost models report about 1.5 to 1.7°C |
| `gain`, warming from watering | 2.0°C | FAO reports roughly 1 to 4°C. We stay cautious. |
| `tcrit`, mustard in flower or pod | -2.0°C | Saskatchewan guidance: affected at -2 to -3°C |
| `tcrit`, potato leaves | -1.0°C | Published hardiness table: damaged at 0 to -2°C |

For mustard worth ₹100 the benefit is **₹3 at +1°C, ₹47 at -3°C and ₹3 at -7°C**. That hump *is* the project. Draw it in the video.

### 4.3 Pump planner

FAO's guidance is that water must reach the end of the field **before** the damaging temperature arrives. So every field has a watering time, a deadline and a benefit. We choose the best set that fits.

- Time is counted in minutes from 18:00. Horizon: 750 (06:30).
- `minutes = area_m2 × 25 mm ÷ 1000 ÷ 40 m³/h × 60 + 10` for setup. A 2,000 m² field takes 85 minutes.
- `deadline` = the first time the field is within 1°C of `tcrit`, or 750 if that never happens.
- Power cuts are gaps in `windows`.

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Job:
    field_id: str
    minutes: int
    deadline: int
    benefit: float

def powered_minutes(clock, windows):
    return sum(max(0, min(clock, b) - a) for a, b in windows)

def choose(jobs, windows, step=5):
    """Best set of fields for one pump. Exact, for times in multiples of `step`."""
    total = powered_minutes(10**9, windows) // step
    best = [(0.0, ())] + [None] * total
    for j in sorted(jobs, key=lambda j: (j.deadline, j.field_id)):
        need = math.ceil(j.minutes / step)
        cap = min(total, powered_minutes(j.deadline, windows) // step)
        for t in range(cap, need - 1, -1):
            if best[t - need] is not None:
                value = best[t - need][0] + j.benefit
                if best[t] is None or value > best[t][0] + 1e-12:
                    best[t] = (value, best[t - need][1] + (j,))
    return list(max((b for b in best if b), key=lambda b: b[0])[1])
```

This matched a brute-force search on 400 random cases. It assumes watering can pause in a power cut and resume.

### 4.4 Every farmer gets an action

| Status | Meaning | Message |
|---|---|---|
| `SAFE` | Damage chance under 10% | No action tonight |
| `SCHEDULED` | Has a pump turn | Turn time and minutes |
| `COVER` | At risk, but no turn | Cover seedlings and nursery beds with straw or cloth |
| `DONE` | Watered | Confirmation |

We do not advise burning anything for smoke.

**Fairness:** the plan shows *why* each field was or was not chosen. A farmer who missed out last night gets 25% extra weight tonight. Say this openly, because a judge will ask.

---

## 5. Contracts (only Claude may change these)

**`data/village/fields.geojson`**, each feature's properties:

```json
{"field_id":"F01","farmer":"Ramesh (fictional)","crop":"mustard","area_m2":2000,"height_m":4.2,"value_inr":18000,"missed_last":false}
```

**`plan.json`**

```json
{
  "village_id": "demo", "night": "2023-01-15", "mode": "replay", "version": 3,
  "reason": "power_cut", "windows": [[0, 300], [390, 750]],
  "fields": [{
    "field_id": "F01", "status": "SCHEDULED", "tmin_c": -2.8, "p_damage": 0.69,
    "deadline_min": 455, "start_min": 120, "end_min": 205, "benefit_inr": 8400,
    "why": "Watering changes the outcome here",
    "temps_c": [6.1, 5.0], "audio_url": null
  }],
  "totals": {"saved_inr": 0, "coldest_first_inr": 0, "first_come_inr": 0}
}
```

`mode` is `live` or `replay`, and the screen must always show which. Numbers above are format examples. `temps_c` holds one value per hour from 18:00 to 06:00, so 13 values.

**API**

| Call | Does |
|---|---|
| `GET /villages/{id}/plan?night=YYYY-MM-DD` | Latest plan |
| `POST /villages/{id}/events` with `{"type":"power_cut","start_min":300,"end_min":390}` | Saves the event, replans, returns the new version |
| `GET /villages/{id}/fields/{field_id}` | One farmer's answer and audio link |

Invalid input returns 400 with a readable message. Replaying the same event twice must not create two cuts.

**Repo**

```
.kiro/agents/  crew/orders/  crew/reports/  config/assumptions.yaml
science/  planner/  backend/  web/  data/  tests/
README.md  CREDITS.md  PAALA_BATTLE_PLAN.md
```

---

## 6. Work orders

**Report format** for every order, in `crew/reports/WO-xx.md`: what changed, the exact test command and its output, what is fake or assumed, what is broken, one wild idea (one sentence).

**Every order:** failing test first, smallest code that passes, full tests run, report written, commit.

### WO-00 Foundation · any agent · Thu 18:30 · 45 min
- Create the repo layout, the agent files, `config/assumptions.yaml` (every number in section 4, with source) and `CREDITS.md`.
- **Done when:** `pytest` runs with one passing test, the first commit is pushed by you, and Crew lists all five agents.

### WO-01 Pick the village and build the ground · frost-scientist · Thu 19:15 · 2.5 h
- Candidates: farmland around **Kotputli** first (field frost was reported in that area on 16 Jan 2023), then the Aravalli foothills of **Jhunjhunu and Sikar** districts. The plains near Fatehpur were colder (-4.7°C on 15 Jan 2023), but flat ground hides the effect we need.
- Terrain: Copernicus GLO-30 from AWS Open Data, bucket `copernicus-dem-30m`. Smooth it lightly, because it includes trees and buildings.
- `science/terrain.py`: `height_above_low_ground(dem, radius_m=500) -> ndarray`
- `science/site.py`: `score_site(dem, cropland) -> float`. Prefer 3 × 3 km boxes with mostly cropland and at least 15 m of relief **between fields**.
- Draw 24 fields by hand on satellite imagery in geojson.io. Farmer names are fictional and labelled so.
- **Tests:** a flat terrain gives height 0 everywhere. A synthetic V-shaped valley gives its lowest height on the valley line.
- **Done when:** `fields.geojson` has 24 valid fields and a picture shows height varying between them.

### WO-02 Frost model · frost-scientist · Thu 19:15 · 2 h
- `science/forecast.py`: `fetch(lat, lon, night, mode) -> DataFrame`. Live: `api.open-meteo.com/v1/forecast`. Replay: `historical-forecast-api.open-meteo.com/v1/forecast`. Hourly: `temperature_2m,dew_point_2m,cloud_cover,wind_speed_10m`. Ask for `wind_speed_unit=ms` and `timezone=Asia/Kolkata`. Save every response to `data/cache/`.
- `science/frost.py`: the three functions from section 4.1.
- **Tests (exact values):**

```python
def test_pooling_weight():
    assert pooling_weight([0, 5, 20, 60]).round(3).tolist() == [0.5, 0.217, -0.236, -0.481]

def test_stability():
    assert stability([0, 0, 100], [0, 2.5, 0], [True] * 3).round(3).tolist() == [1.0, 0.368, 0.0]

def test_village_average_is_preserved():
    t = field_temps([2, 2], [1, 0.4], pooling_weight([0, 5, 20, 60]))
    assert np.allclose(t.mean(axis=1), 2)
```

- **Done when:** a 24-field temperature table prints for **tonight** and for 14 to 18 Jan 2023.

### WO-03 Pump planner · pump-planner · Thu 19:15 · 2 h
- `planner/benefit.py` and `planner/schedule.py` from sections 4.2 and 4.3, plus `build_plan(fields, temps, windows, reason) -> dict` matching section 5.
- **Tests:** compare with brute force on 200 random 9-job cases, and:

```python
J = [Job("A", 60, 60, 10), Job("B", 60, 120, 9), Job("C", 120, 120, 15), Job("D", 60, 240, 4)]

def test_full_power():
    assert [j.field_id for j in choose(J, [(0, 240)])] == ["A", "B", "D"]

def test_power_cut():
    assert [j.field_id for j in choose(J, [(0, 60), (120, 240)])] == ["A", "D"]

def test_hump():
    assert benefit(100, -3, -2) > 4 * benefit(100, 0, -2)
    assert benefit(100, -3, -2) > 4 * benefit(100, -6, -2)
```

- Also test: no fields, no power all night, a field longer than the night, and a replan at 23:00 that keeps finished fields as `DONE`.
- **Done when:** all tests pass and a plan prints for the village.

### WO-04 Satellite proof · frost-scientist · Fri 09:00 · 5 h, hard stop
- **You** create a free NASA Earthdata login and sign in yourself. Data: `ECO_L2T_LSTE` version `002`, 70 m, through the `earthaccess` Python library. Keep cloud-free scenes between 22:00 and 07:00 IST, December to February, any year.
- For each night, compare our predicted cold pattern with the satellite's pattern across cropland.
- Report Spearman correlation and the overlap of the coldest 20% of pixels (chance is 20%). Compare with two simple baselines: raw elevation, and the plain forecast, which is the same everywhere.
- **Tune on some nights, test on other nights.** Never report the tuning nights as proof.
- **Be exact about the claim:** the satellite measures *surface* temperature, not air temperature. We are testing the **pattern**, not the exact degrees.
- **Done when:** one honest chart and one sentence exist. If it looks weak, say so and use the fallback: compare the village forecast with reported station minimums from January 2023.

### WO-05 AWS backend · cloud-builder · Fri 09:00 · 6 h
- SAM template: EventBridge Scheduler, Step Functions, Lambda (Python 3.12), API Gateway HTTP API, DynamoDB (on demand), S3.
- Do not use reserved concurrency. New accounts can be limited to 10.
- Build against a saved `plan.json` first, so nothing waits on the science.
- **Tests:** each API call, bad input gives 400, the same event twice gives one cut, and a failed forecast keeps the last good plan and marks it stale.
- **You** run `sam deploy --guided` and set a $10 budget alert.
- **Done when:** the public API returns a real plan and the schedule has run once by itself.

### WO-06 3D control room · map-maker · Fri 09:00 · 8 h, then polish
- Vite + MapLibre GL. 3D terrain from AWS Open Data Terrain Tiles (`https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png`, encoding `terrarium`). Ground image: our own Sentinel-2 crop, credited.
- Night scene. Fields coloured by status and temperature. A time slider from 18:00 to 06:30. Drifting cold-air lines that follow the terrain downhill.
- A toggle between **Coldest first**, **First come** and **Paala**, with one large number: crop value saved.
- A big **Power cut** button.
- Show `LIVE` or `REPLAY`, the height exaggeration, and "flow lines are illustrative". Colour is never the only signal.
- **Done when:** a stranger can say what is happening within 15 seconds, and it runs smoothly on your laptop.

### WO-07 Farmer page and Hindi voice · map-maker + cloud-builder · Sat 09:00 · 3 h
- One phone screen: a huge answer, a turn time, a play button. No map, no jargon, no login.
- Amazon Polly Hindi voice, saved to S3. If one clip fails, the text still shows.
- A Hindi speaker must check these lines:

```text
SCHEDULED: {name} जी, आज रात आपके {crop} के खेत में पाला पड़ने का खतरा है। आपकी पानी की बारी {time} बजे है। आपको {minutes} मिनट मिलेंगे।
COVER:     {name} जी, आज रात आपके खेत में पाले का खतरा है, लेकिन पंप की बारी समय पर नहीं आ पाएगी। छोटे पौधों और नर्सरी को पुआल या कपड़े से ढक दीजिए।
REPLAN:    {name} जी, बिजली जाने से समय बदल गया है। आपकी नई बारी {time} बजे है।
```

- **Done when:** someone over 50 understands it without help.

### WO-08 The power cut · all · Sat 12:00 · 3 h
- Press the button: event saved, plan rebuilt, map changes, affected farmers get a new voice message.
- Show the old and new plan side by side, and the real elapsed time.
- **Done when:** it works 10 times out of 10 on the live URL. **This is the demo. It beats every other feature.**

### WO-09 The evidence · pump-planner · Sat 12:00 · 2 h
- Using the real village and January 2023 nights, run 500 random draws of forecast error. Compare Paala, coldest first, earliest deadline and first come.
- Repeat with `gain` at 1, 2 and 3°C and show the range. If Paala ever loses, report it.
- **Done when:** one chart and one sentence: "On *N* replayed nights, Paala saved *X* times the crop value of coldest-first, in simulation."

### WO-10 Break it · truth-checker · Sat 18:00 · 2 h
- Try: no internet forecast, zero frost, every field frozen, a power cut all night, two cuts, a tiny phone, a fresh browser, a double click on the button.
- Check every number on screen against `config/assumptions.yaml`.
- **Done when:** the worst three problems are fixed or removed.

---

## 7. Timeline and gates

| When | Work | Gate: if it fails, do this |
|---|---|---|
| **Thu 18:00–23:30** | WO-00, then 01, 02, 03 in parallel | **23:30:** a real 24-field frost table for tonight. If not, drop site scoring and choose the village by eye. |
| **Fri 09:00–23:00** | WO-04, 05, 06 in parallel | **14:00:** satellite scenes found, or switch to the fallback. **22:00:** public API and a plain map working together. If not, cut the cold-air lines. |
| **Sat 09:00–23:00** | WO-07, 08, 09, then 10 | **18:00 feature freeze.** Power cut works live. If not, drop wildcards and fix only this. |
| **Sun 09:00–13:00** | Fixes, writeup, README | **13:00 code freeze** |
| **Sun 13:00–18:00** | Film, edit, upload | **18:00:** video plays when signed out |
| **Sun 18:00–20:00** | Submit, then check every link | Four hours of safety left |

Sleep at least six hours each night. Tired decisions cost more than lost hours.

**Cut in this order:** wildcards → Hindi replan audio → cold-air lines → satellite imagery → live nightly run.
**Never cut:** the frost model, the planner, the power cut, AWS hosting, the video.

**If you are solo:** skip wildcards and run at most two agents at once. You are the bottleneck, because every result needs your eyes.

---

## 8. Creative licence

The plan sets the floor, not the ceiling. Every report must include one wild idea. Each evening Claude picks **at most one**, and only if it passes all four tests:

1. Takes three hours or less
2. Visible in the video within 10 seconds
3. Cannot break the power-cut demo
4. Starts before Saturday 18:00

| Wildcard | Why it could be unforgettable |
|---|---|
| **Beat the Frost** | The judge gets 60 seconds to choose fields by hand, then sees Paala's score next to theirs. The best candidate here, because losing makes the idea click. |
| **Tonight, for real** | Run it live on Friday and Saturday night and show the forecast next to the morning result |
| **Two thermometers** | Put cheap thermometers at a high and a low spot nearby overnight, and show the actual difference |
| **The phone rings** | A real phone plays Ramesh's message in the video |
| **The missed field** | Follow the farmer who does *not* get a turn. Honest and moving, and it shows you thought about fairness. |
| **Three-night plan** | Cold waves last days. Wet soil holds heat, so start before the first frost. |
| **"Bijli chali gayi"** | A farmer says it aloud, and Amazon Transcribe triggers the replan |

**Director's pick: Beat the Frost.** It turns a scheduling algorithm into something people play and share, which the judging criteria mention directly.

---

## 9. The video (2:50)

| Time | Screen | Words |
|---|---|---|
| 0:00–0:12 | Black, then a frosted field | "Frost is coming. One pump, 24 fields. Which do you water first? The coldest? That's the wrong answer." |
| 0:12–0:30 | Ramesh's phone | Who he is and what one night can cost him |
| 0:30–0:55 | Cold air pools across the 3D village | "Cold air flows like water. Same village, same night, different fate." |
| 0:55–1:15 | The benefit hump | "Too cold, water won't save it. Too warm, it doesn't need it. Paala finds the middle." |
| 1:15–1:50 | **Power cut pressed. Plan rebuilds. Phone speaks.** | Almost no talking. Show the timer. |
| 1:50–2:10 | January 2023 replay, then the satellite chart | One number, with "in simulation" said aloud |
| 2:10–2:35 | Real AWS console: the Step Functions run, the schedule, DynamoDB | "Every evening at 3 PM this runs by itself." |
| 2:35–2:50 | A farmer's reaction, then the live URL | "Paala. Save the fields you can." |

Record the screen at 1080p. Film every shot twice. Add captions. Read it aloud with a timer before editing.

**Talk to one real farmer by Saturday.** Ask: *How do you decide who gets water on a frost night? What would make you trust this?* Get permission before recording or quoting. One honest sentence, even a criticism, beats any slide.

---

## 10. Writeup skeleton

1. **The problem:** one farmer, one night, one pump
2. **The surprising part:** why the coldest field is the wrong choice
3. **How it works:** frost model, benefit, planner
4. **Where AWS fits:** the diagram, and why each service is there
5. **How we checked it:** the held-out satellite nights, and the simulation
6. **What it cannot do:** see below
7. **How it was built:** Claude directed and Kiro Crew built, with one thing the agents got wrong and how you caught it
8. **Credits and AI tools**

### Say these limits out loud

- Forecasts can miss by more than a degree. We give chances, not promises.
- Field boundaries and farmer names are illustrative.
- Pump flow, water depth and crop values are assumptions, listed in the repo.
- Benefits come from simulation, not a field trial.
- Extra water can harm some crops and soils. Local agriculture officers know best.

### Questions you must be able to answer yourself

- Why not simply water the coldest field?
- Why is the planner guaranteed to find the best answer for the numbers it is given?
- What happens if the forecast is wrong by 2°C?
- What breaks first with 10,000 villages?
- Is it fair to the farmer who gets no water?

If you can't answer one without Claude, stop and learn it. An Amazon interviewer will ask.

---

## 11. Biggest risks

| Risk | Early sign | Response |
|---|---|---|
| Chosen village is too flat | Fields differ by under 0.5°C | Move to the next candidate tonight, not tomorrow |
| No clear satellite nights | None found by Fri 14:00 | Use the station fallback and say so |
| AWS account blocked | First deploy fails | Deploy a hello-world **tonight**, and ask on the WeMakeDevs Discord early |
| Agents overwrite each other | Surprise changes in a diff | One owner per folder, commit before every launch |
| Agents fake a result | Perfect numbers, no data file | Truth-checker reruns from raw data |
| Beautiful map, weak product | Saturday noon with no power cut | Stop the map work. WO-08 only. |

---

## 12. Sources

- Hackathon: [overview](https://www.wemakedevs.org/aws/winter) · [rules](https://www.wemakedevs.org/aws/winter/rules)
- January 2023 crop losses: [Down To Earth](https://www.downtoearth.org.in/news/climate-change/frost-causes-heavy-damage-to-potato-vegetable-crops-in-north-india-87256)
- Fatehpur at -4.7°C: [Outlook](https://www.outlookindia.com/national/cold-wave-conditions-prevail-in-rajasthan-news-253820) · Kotputli field frost: [Scroll](https://scroll.in/video/1041976/watch-frost-on-crops-ice-in-pipes-as-temperature-drops-below-freezing-point-in-rajasthan)
- Watering and timing: [FAO, chapter 7](https://www.fao.org/4/y7223e/y7223e0d.htm) · Cold air and low ground: [FAO, chapter 6](https://www.fao.org/4/y7223e/y7223e0c.htm)
- Forecast error: [Frontiers in AI, 2022](https://www.frontiersin.org/journals/artificial-intelligence/articles/10.3389/frai.2022.963781/epub)
- Crop limits: [Saskatchewan](https://www.saskatchewan.ca/business/agriculture-natural-resources-and-industry/agribusiness-farmers-and-ranchers/sask-ag-now/crops/fall-frost-on-crops) · [hardiness table](https://pmc.ncbi.nlm.nih.gov/articles/PMC10202904/table/Tab2)
- Data: [Copernicus DEM](https://registry.opendata.aws/copernicus-dem/) · [Open-Meteo archive](https://open-meteo.com/en/docs/historical-forecast-api) · [ECOSTRESS](https://www.earthdata.nasa.gov/data/catalog/lpcloud-eco-l2t-lste-002)
- Kiro: [Crew install](https://github.com/kirodotdev/KiroCrew/blob/main/docs/guides/install.md) · [agent files](https://kiro.dev/docs/custom-agents/configuration-reference/) · [sub-agents](https://kiro.dev/docs/custom-agents/subagents/)

---

## Start now

1. Create the empty GitHub repo and add this file. Commit.
2. Deploy any hello-world to AWS to prove the account works.
3. Install Kiro Crew. Stop at 20:00 if it fights you.
4. Open the Claude director chat with the prompt in section 2.
5. Launch WO-00.
