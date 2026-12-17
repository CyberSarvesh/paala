# Truth check

Branch `truth-check`, 17 Dec 2026. Nothing pushed, nothing deployed.

## Short answers

1. **Missed frost:** real. Some stations went to -2.0 °C. Our bias correction **failed**: it caught none of the 4 air frosts.
2. **One pump:** was not believable (fields up to 3.5 km apart). Now one cluster, all within 170 m. The terrain effect has almost vanished as a result.
3. **Is Paala better:** there was a real bug, now fixed. In exact expected value it is never below a simple rule. Single nights can still go either way.
4. **Satellite:** did not confirm the terrain effect. Now labelled as an assumption.

## 1. The missed frost

**The "forecast" we replay is not the evening-before forecast.** Open-Meteo's historical-forecast series stitches the first hours of successive model runs
(https://open-meteo.com/en/docs/historical-forecast-api). For comparison, one named model (GFS) at the village, stitched and previous-day run:

| Evening | Replayed series (best match) | GFS stitched | GFS previous-day run |
|---|---|---|---|
| 13 Jan | 6.6 | 5.8 | 7.5 |
| 14 Jan | 3.6 | 3.6 | 3.8 |
| 15 Jan | 2.8 | 4.4 | 4.8 |
| 16 Jan | 3.0 | 4.3 | 4.9 |
| 17 Jan | 2.9 | 5.7 | 5.4 |
| 18 Jan | 4.8 | 6.0 | 6.7 |

(https://previous-runs-api.open-meteo.com/v1/forecast with `models=gfs_seamless`. Its documentation says most models are archived from January 2024, with GFS from March 2021, yet it returned 2023 values, so treat these as indicative.)
The GFS day-ahead run was warmer than GFS stitched on 5 of 6 nights.

**Stations.** The five nearest WMO stations. Minimums are decoded from the official SYNOP reports relayed by Ogimet (https://www.ogimet.com/cgi-bin/getsynop). The source URL of every value is in `data/village/station_frost_week.csv`.
NOAA's daily summaries returned 404 for four of the five.

Station minimum / forecast at that station (°C):

| Evening | Narnaul 39 km | Alwar 40 km | Pilani 97 km | Jaipur 104 km | Sikar 108 km |
|---|---|---|---|---|---|
| 13 Jan | 8.0 / 6.4 | 9.5 / 9.2 | 2.9 / 4.7 | 8.5 / 8.7 | 3.5 / 4.7 |
| 14 Jan | 4.0 / 4.3 | 6.9 / 5.9 | 1.6 / 3.1 | 5.6 / 3.4 | 0.5 / 2.2 |
| 15 Jan | 3.0 / 2.9 | **0.0** / 4.4 | 1.9 / 2.2 | 4.7 / 3.1 | **-2.0** / 1.9 |
| 16 Jan | 1.5 / 2.7 | **-0.5** / 5.7 | 1.2 / 1.6 | 5.2 / 3.2 | 0.5 / 2.5 |
| 17 Jan | 0.5 / 3.6 | 0.5 / 5.9 | missing / 3.4 | 5.7 / 3.9 | **-1.5** / 3.4 |
| 18 Jan | 2.2 / 5.1 | 2.2 / 6.9 | 5.7 / 5.8 | 6.6 / 6.1 | 4.5 / 6.2 |

**Correction.** One number: the mean of (station - forecast) over 587 station-nights in Dec 2021 to Feb 2022 and 1 Dec 2022 to 12 Jan 2023.
It is **-1.119 °C**. The rule and thresholds were committed (`07d03fc`) before the frost week was scored, and it was scored once.
I had seen a few raw Alwar reports for 12 to 15 Jan while checking the data format, before fixing the rule.

| Event, 29 station-nights | | Hits | Misses | False alarms | Correct quiet |
|---|---|---|---|---|---|
| Air frost (min ≤ 0 °C) | without | 0 | 4 | 0 | 25 |
| | with | 0 | 4 | 0 | 25 |
| Ground frost possible (min ≤ 4 °C) | without | 10 | 8 | 4 | 7 |
| | with | 15 | 3 | 4 | 7 |

Mean absolute error: 2.03 °C without, 1.91 °C with. **For air frost the correction fails.** The 4 °C row looks better, but that threshold is my assumption,
the nights are not independent, and 6 nights is not a validation. The stations disagree in sign (Jaipur +1.25, Alwar -2.43), so one pooled number is crude.
The correction is not used in the app.

**Was it ground frost?** Cannot be determined. It is consistent with ground frost, but no reading shows it. What I searched:

- The five stations' 03 UTC reports, mornings 14 to 19 Jan: no ground-state or grass-minimum group in any (section 555 is empty).
- ECOSTRESS: no clear pass from 13 to 18 Jan.
- IMD press releases: on 17 Jan IMD **forecast** "Ground Frost conditions in isolated places" including Rajasthan for 18 Jan
  (https://internal.imd.gov.in/press_release/20230117_pr_2110.pdf). The releases of 17, 18 and 19 Jan record no observed ground frost.
  They do record observed minimums of -2.7 °C at Churu (morning of 17 Jan) and -1.5 °C at Sikar (morning of 18 Jan); the Sikar value matches our table.
- A search summary says IMD releases of 11 and 13 Jan warned of a cold wave in parts of Rajasthan for 15 to 17 Jan. I did not open those two.
  So do not say nobody forecast the cold; say our forecast input did not show frost.

The two nearest stations read 3.0 and 0.0 °C on 15 Jan, and FAO says temperature falls faster near the radiating surface on clear nights
(https://www.fao.org/4/y7223e/y7223e07.htm). The news report (Scroll) is a video post; its -4 °C figure is for Fatehpur, about 130 km away.

**Hindsight scenario.** Added as "Hindsight: matched to the observed minimum (not a forecast)": village low 1.5 °C, the mean of the two nearest stations.
**It still puts no field at risk** (₹0). I did not add a ground offset to manufacture frost. Using the coldest station instead (Sikar, -2.0 °C, 108 km) would be picking the answer.

## 2. One pump

The project had **no pump position at all**. Old fields, distance from the forecast point in metres:

```
F01:1930 F02:1312 F03:1318 F04:1484 F05:1546 F06:951  F07:1585 F08:1577 F09:878  F10:1331 F11:994  F12:1134
F13:474  F14:1221 F15:1195 F16:153  F17:850  F18:816  F19:1638 F20:1071 F21:1160 F22:1404 F23:1456 F24:1876
farthest pair 3552 m; only 2 of 24 within 500 m of the fields' centre
```

New: the pump is at the forecast point (27.6782, 76.22962), with 4 rows of 6 fields, 10 m apart, all on ESA WorldCover cropland. Distances to field centres:

```
F01:170  F02:123  F03:88   F04:86   F05:117  F06:164  F07:151  F08:102  F09:59   F10:28   F11:58   F12:106
F13:146  F14:86   F15:36   F16:41   F17:91   F18:149  F19:170  F20:125  F21:91   F22:85   F23:109  F24:143   (max 170)
```

Names, crops and ids are unchanged, areas within 1 m². Heights now run from 2.2 to 5.4 m (before: 0.6 to 13.7 m).
The old test that required a 5 m height spread was replaced by one that requires a connected cluster within 500 m of the pump.

## 3. Is Paala really better?

**How far apart the fields are** (forecast minimum, warmest minus coldest): terrain ON **0.33 °C**, terrain OFF 0.00 °C. It was about 1.1 °C with the scattered fields.

**Before the fix.** The old losses were on the average, not just single draws (5 cases with terrain off). A new test on the old planner:

```
AssertionError: 6 cases below a simple rule: [(3.0, 3.0, -3, 'earliest_deadline', 125275, 127623), (0.0, 1.0, -3, 'earliest_deadline', 33450, 34232), ...
```

(terrain amp, watering gain, village low, rule, Paala, rule). One case had terrain on.

**The bug: rounding.** The old planner rounded every watering time up to 5-minute steps, which wasted enough pump time to lose to the simple rules.
I first put the cause down to forecast-deadline uncertainty. That was wrong: the old planner with 1-minute steps is below a rule in **0** cases.

**What I changed goes further than the fix needed.** The planner now maximises the same expected value the simulation averages, with an exact search over sets of fields,
so "never below a rule" holds by construction. The scoring was not changed. Against the simple 1-minute fix, over 30 frost cases it is worth a median
+₹2,107 (3.7%), at most +₹10,140 (22.5%), never less. The price: a pump turn may now end after the field's forecast deadline, when it still has a chance of helping.
If you would rather have the one-line fix, say so.

**After the fix**, simulation means (₹, 500 draws, gain 2 °C, shared error, power cut 23:00 to 00:30):

```
terrain level    at_risk paala  coldest  earliest  first_come
ON   as issued  2.8   0      0      0       0       0
ON   +1         5     16987   16987   16987   16987
ON    0        22     44980    9440   36066   15448
ON   -1        24     78442   23834   62963   32488
ON   -2        24    101835   40036   48052   48421
ON   -3        24     97873   49689   88759   53829
ON   -4        24     62243   45772   44066   44312
OFF  +1         6     17934   17934   17934   17934
OFF   0        24     44701   15420   15420   15420
OFF  -1        24     79178   31465   78039   31465
OFF  -2        24    102794   47542   99714   47542
OFF  -3        24     96195   53954   91689   53954
OFF  -4        24     60039   43699   43699   43699
```

All 84 cases, classified on the exact expected value (the sampled means are kept in `evidence_cases.csv` beside it):

```
cases: 84, draws per case: 500
vs coldest_first: losses 0, ties 20, wins 64
vs earliest_deadline: losses 0, ties 20, wins 64
vs first_come: losses 0, ties 20, wins 64
```

Some 500-draw sample means are still slightly below a rule (terrain off, error per field). That is sampling noise; with 100,000 draws Paala is ahead in the four cases checked.

**Single nights:** Paala can still do worse than a rule on up to 211 of 500 draws. Say "on average", never "always".

**After a power cut** (the live demo). The simple rules are scored as if they knew about the cut from 18:00, while Paala replans at 23:00. Paala is still not below either in any scenario:

```
scenario      Paala    coldest  first come
low  1 C     20,513    20,513   20,513
low  0 C     50,002    11,259   17,807
low -1 C     84,354    26,096   35,189
low -2 C   1,01,311    42,716   50,232
low -3 C     86,830    49,544   52,201
low -4 C     54,998    40,763   39,441
```

## 4. Satellite check

10 clear scenes on 10 nights; 5 held out. Not rerun or retuned.

| Held-out night | Stillness | Paala model | Raw elevation | Uniform | Coldest-20% overlap, model / elevation |
|---|---|---|---|---|---|
| 2022-01-06 | 0.00 | undefined | 0.22 | undefined | undefined / 0.31 |
| 2023-02-19 | 0.05 | -0.16 | 0.10 | undefined | 0.18 / 0.16 |
| 2025-02-15 | 0.95 | 0.18 | 0.13 | undefined | 0.35 / 0.37 |
| 2026-01-22 | 0.00 | 0.12 | 0.26 | undefined | 0.24 / 0.16 |
| 2026-12-12 | 0.93 | -0.12 | 0.14 | undefined | 0.19 / 0.27 |
| **Median** | | **0.00** | **0.14** | | 0.22 / 0.27 (chance 0.20) |

Only 2 held-out nights were still and clear, which is when the effect should show.

"Terrain effect: assumption, not confirmed by our satellite test" is now in the map legend, the README and `assumptions.yaml`.
The yaml also claimed `amp_c` and `h0_m` were "tuned in WO-04". That was false and is corrected.

## What changed

```
66cd22b truth-check 4: label the terrain effect as an unconfirmed assumption
e17cf91 truth-check 3: planner maximises the same expected value the simulation scores
d969f93 truth-check 2: one connected field cluster round a defined pump
2080d40 truth-check 1b: frost-week station scores and a labelled hindsight scenario
07d03fc truth-check 1a: freeze the station bias correction before scoring the frost week
```

Checks at the end:

```
pytest:           141 passed
web npm test:     Tests  17 passed (17)
web npm run build: built in 3.47s
```

In the running map I checked the new scenario, the label, the -2 °C numbers and the power cut, with no console errors. I looked at the 3D map at -2 °C: the 24 fields are large and distinct, a big improvement; some labels on the right run off the edge in a narrow window.
Planner memory and time at -2 °C: peak 188 MiB and 0.82 s before a cut, 22 MiB and 0.11 s after. The Lambda is set to 512 MB.

Numbers the map shows now:

```
Archived forecast        at-risk  0   Paala ₹0
Hindsight (1.5 C)        at-risk  0   Paala ₹0
village low  1 C         at-risk  5   Paala ₹20,513   coldest ₹20,513   first come ₹20,513
village low  0 C         at-risk 22   Paala ₹58,358   coldest ₹13,175   first come ₹27,339   after cut ₹50,002
village low -1 C         at-risk 24   Paala ₹99,600   coldest ₹30,565   first come ₹39,443   after cut ₹84,354
village low -2 C         at-risk 24   Paala ₹1,21,102 coldest ₹50,084   first come ₹58,097   after cut ₹1,01,311
village low -3 C         at-risk 24   Paala ₹1,05,188 coldest ₹58,158   first come ₹62,434   after cut ₹86,830
village low -4 C         at-risk 24   Paala ₹65,317   coldest ₹47,912   first come ₹48,835   after cut ₹54,998
```

## Still wrong

- **We cannot predict this frost.** On the real night the app says nothing is at risk and shows ₹0, and it still opens there.
- **The terrain story is weak twice over:** not confirmed by satellite, and only 0.33 °C across one pump's fields. Do not lead the video with it. The pump-timing result holds with terrain off.
- The stations are 39 to 108 km away. None is at the village.
- The guarantee is about expected value under our own assumed error (1.6 °C), not measured outcomes. Crop values are made up. With the fairness weight on, unweighted totals could fall below a rule by design.
- The pump position is assumed. The cluster was checked against a 2021 land-cover map only, not against current imagery.
- The planner search is limited to 24 fields, and was not tried on Lambda.
- `crew/reports/WO-09.md` and its ratios are out of date; use this report.
- The backend's demo plan still uses a made-up fixture village, not these fields.

## Files downloaded

Public data only, into `data/cache/` (station list 2.9 MB from NOAA, SYNOP text from Ogimet, forecasts from Open-Meteo, three IMD press releases). The station reports and forecasts behind the frozen correction are now committed, so it can be checked without downloading again. The other attempts (NOAA daily files, mostly error pages) are not.

## What I need from you

1. **A farmer question:** have they seen frost on crops on nights when the air was a few degrees above zero? It is the one thing that would explain the real night.
2. **A look at the cluster** on satellite imagery before filming (27.6782, 76.22962).
3. **Your decision on merging** `truth-check` into `main`.
4. **A choice for the video:** the honest line is "the forecast missed this frost, and our simple correction did not catch it either". The pump result is then shown on labelled what-if nights.
