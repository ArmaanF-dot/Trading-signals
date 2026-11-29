# Cushing oil tanks from every free satellite source, combined

**Verdict: No edge: combining every free source still does not call the weekly Cushing change. Radar does now see Cushing stock levels (hold-out correlation about 0.79), a real step up on the optical study, but not precisely enough for weekly calls.**

Retest of the Sentinel-2 study (reports/oil_tank_satellite.md). This time each tank gets every free look we can find: Sentinel-2 from both tiles, Landsat 7, 8 and 9, and Sentinel-1 radar, which sees through cloud and does not need the sun. A tank reading is kept whenever that tank is clear, even if the rest of the scene is cloudy. Optical readings are corrected for sun height and sun direction (and which Landsat satellite), radar for season. Tanks and fits use 2016-2020, calibration and method choice 2021-2022, and everything marked hold-out is 2023 onwards.

## Each source on its own

Each reading is turned into a Cushing stocks estimate (million barrels) and compared with EIA.

| Source | Images | Tanks used | Hold-out readings | Hold-out corr with stocks | Hold-out error sd (m bbl) |
|---|---|---|---|---|---|
| S2 shadow share | 594 | 12 of 285 | 173 | -0.28 | 6.2 |
| S2 roof brightness | 594 | 16 of 285 | 176 | -0.23 | 6.5 |
| Landsat roof brightness | 738 | 9 of 285 | 121 | 0.17 | 6.3 |
| S1 radar mean | 403 | 159 of 285 | 113 | 0.76 | 3.9 |
| S1 radar peak | 403 | 156 of 285 | 113 | 0.79 | 3.7 |
| S1 radar cross-pol | 403 | 117 of 285 | 113 | 0.30 | 5.8 |

For scale: the first study's Sentinel-2 estimate missed by 14.0m bbl (sd) with correlation 0.14. A typical EIA weekly move is 1.2m bbl.

## Calling the weekly change before EIA publishes

Combined (pre-set rule, sources with 2021-22 correlation above 0.2): S2 shadow share, S2 roof brightness, S1 radar mean, S1 radar peak, S1 radar cross-pol. Hold-out weeks with at least one reading: 186 of 203, 3.9 readings a week on average. Radar only is shown too, but that choice was made after seeing the hold-out, so treat it as a best case.

| Sources | Forecast | Weeks (hold-out) | Corr with actual change | Direction right | Mean miss (m bbl) | Miss if you guess no change |
|---|---|---|---|---|---|---|
| Combined | Image level vs last EIA number (picked on 2021-22) | 186 | 0.12 | 49% | 1.24 | 0.98 |
| Combined | Image this week vs image last week | 168 | 0.01 | 51% | 3.39 | 0.95 |
| Radar only | Image level vs last EIA number (picked on 2021-22) | 128 | 0.06 | 51% | 1.23 | 1.03 |
| Radar only | Image this week vs image last week | 47 | 0.26 | 51% | 3.15 | 1.01 |

## Would it pay?

Trade: on the EIA release day (Tuesday close to Wednesday close), short WTI if the images say Cushing built, long if it drew. The spread version trades WTI against Brent (two legs, double cost).

| | Corr of Cushing change with release-day return | Gross a year | Net, low cost (0.1%) | Net, UK retail (2.5%) |
|---|---|---|---|---|
| WTI, perfect foresight 2016-26 | 0.13 | -5.3% (t -0.7); other way round 5.3% | -10.5% | -135.3% |
| WTI minus Brent, perfect foresight 2016-26 | 0.03 | 0.8% (t 0.2); other way round -0.8% | -9.6% | -259.2% |
| WTI, combined image forecast, hold-out | | 2.0% (t 0.2) | -3.2% (t -0.4) | -128.0% |
| WTI minus Brent, combined image forecast, hold-out | | 5.3% (t 0.8) | -5.1% (t -0.8) | -254.7% |
| WTI, radar only image forecast, hold-out | | 6.6% (t 0.6) | 1.4% (t 0.1) | -123.4% |
| WTI minus Brent, radar only image forecast, hold-out | | -6.7% (t -0.8) | -17.1% (t -2.1) | -266.7% |

## Super-resolution experiment

A random half of the usable Sentinel-2 scenes (127) were upscaled from 10 m to 2.5 m with SEN2SRLite (ESA OpenSR, open weights), then read exactly like the originals. Same scenes, same tank-picking rule, so any difference is the upscaler. Tanks picked and calibrated on scenes before 2024, judged on 2024 onwards.

| Reading | Version | Tanks used | Hold-out corr with stocks | Hold-out error sd (m bbl) |
|---|---|---|---|---|
| Shadow share | original | 52 | 0.33 | 5.3 |
| Shadow share | super-res | 46 | 0.28 | 4.9 |
| Roof brightness | original | 46 | 0.25 | 6.1 |
| Roof brightness | super-res | 46 | 0.25 | 6.1 |

Invented-detail check: each 2.5 m output was shrunk back to 10 m and compared with what the satellite recorded. The median tank differs by only 1.8% and 0.01% of tank readings differ by more than 10%. That is by design: the model is built so its output averages back to the input. So whatever it adds lives entirely inside each 10 m pixel, which is exactly where a roof shadow sits and exactly what no check can verify. The overlay pictures (reports/oil_tank_pics/) show what it adds: crisper tank edges (red and cyan rims) and smooth rings on the roofs, the look of a tank learned from training images rather than new information about this tank's fill.

## Reading it

- More looks per tank help coverage: cloud no longer wipes out whole weeks, and radar adds a reading every 6-12 days whatever the weather.
- Radar is the real improvement. A floating roof changes how the radar bounces between roof and tank wall, so backscatter tracks fill with no sun or cloud problems. It gets the level to within a few million barrels, against 14m before.
- But a few million barrels is still two to three times a normal weekly move, and passes are 6-12 days apart, so it cannot call this week's number reliably.
- Optical (Sentinel-2, Landsat) stays too coarse: at 10-30 m a roof shadow is a pixel or two, and upscaling cannot add information the satellite never recorded.
- Even perfect advance knowledge of the Cushing number barely moves WTI on release day: traders watch the national number, and private Cushing surveys (Monday) and API (Tuesday) come out first.
- UK retail costs of 2-3% a round trip are many times a typical release-day move, so a weekly oil trade cannot survive them whatever the signal.

Data: Microsoft Planetary Computer (Sentinel-2 L2A, Landsat C2 L2, Sentinel-1 RTC), EIA series W_EPC0_SAX_YCUOK_MBBL, RWTC, RBRTE. Rebuild readings with `python scripts/oil_tanks_multi_fetch.py` and the upscaled set with `python scripts/oil_tanks_sr.py`.
