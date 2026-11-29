# Free satellite imagery and earnings: plan

Written 28 Nov 2026, before any results. The Cushing oil-tank test (PR #23) failed because 10 m
Sentinel-2 pixels cannot measure a tank roof precisely. This study picks two targets where free
imagery is the right size for the thing being measured.

## Study A: crop health (MODIS NDVI, 2000-2026)

- **Data.** MOD13Q1 16-day 250 m NDVI from Microsoft Planetary Computer (free, no key), read at
  1 km over the US Corn Belt, cropland pixels only (mask built from 2001-05 images).
- **Signal.** NDVI anomaly for each composite versus the same calendar slot in all earlier years
  (expanding window, so no future data), June to September. Treated as public 24 days after the
  composite starts (16-day window plus NASA's usual delay).
- **Sanity check.** Does the late-July/August anomaly track the US corn yield surprise (yield
  versus its trend)? If not, the rest is pointless.
- **Market tests.**
  1. Corn and soybean futures (Yahoo continuous ZC=F, ZS=F) over the 16 trading days after each
     composite is public. A greener crop means more supply, so the trade is short when NDVI rises.
  2. Earnings reactions of crop-exposed US stocks (ADM, BG, DE, AGCO, CF, MOS, NTR, CTVA, FMC):
     does the latest NDVI anomaly before an earnings date predict the earnings-day return (EAR,
     from the PEAD study's EDGAR 8-K dates)?
- **Out of sample.** Rules and signs fixed on 2000-2014 (futures) or 2017-2021 (earnings); judged
  on 2015-2026 and 2022-2026.

## Study B: mine activity (Sentinel-2, 2017-2026)

- **Mines** (open pits in mostly dry places, owned by US-listed firms with EDGAR earnings dates):
  Freeport (Morenci, Bagdad), Southern Copper (Toquepala, Cuajone, Buenavista), MP Materials
  (Mountain Pass), Peabody (North Antelope Rochelle), Coeur (Rochester).
- **Signal.** For each clear scene, the share of bare-ground pixels in the mine box whose surface
  changed since the previous clear scene (shortwave-infrared and near-infrared change). Moving rock
  and building stockpiles shows up as change. Quarterly average, then year-on-year change, measured
  before quarter end.
- **Test.** Does a rise in activity predict the earnings-day return for that quarter, and the
  20/60-day return after it? Signs fixed on 2017-2021, judged on 2022-2026.

## Costs and verdict rule

Stocks: 2.5% round trip (2-3% band used across this repo). Futures are reported at 2.5% too and at
a realistic 0.2%. An edge needs the out-of-sample result to have the expected sign, a t-stat above
2, and to survive costs. Anything else is reported as no edge.
