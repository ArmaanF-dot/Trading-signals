# Free satellite imagery and earnings

Plan: [satellite_plan.md](satellite_plan.md). Code: `edge/satellite.py`. Data: `data/satellite/`.

## Study A: Corn Belt crop health (MODIS NDVI)

Sanity check: July-August NDVI anomaly vs the US corn yield miss against trend, 2005-2024 (20 years): correlation **+0.77**. The imagery sees the crop.

### Corn, soybean and wheat futures after each summer composite is public (16 trading days, 0.2% cost)

Short when NDVI is above normal, long when below. t-stat uses one average per year.

| Future | Period | Obs | Years | Mean net | t | Corr(NDVI z, return) |
|---|---|---|---|---|---|---|
| ZC=F | 2000-2014 | 70 | 10 | -1.01% | -1.17 | +0.15 |
| ZC=F | 2015+ | 78 | 12 | -0.82% | -0.26 | +0.28 |
| ZS=F | 2000-2014 | 70 | 10 | +1.77% | +2.11 | -0.08 |
| ZS=F | 2015+ | 78 | 12 | +0.63% | +1.32 | -0.01 |
| ZW=F | 2000-2014 | 70 | 10 | -1.06% | -0.77 | +0.07 |
| ZW=F | 2015+ | 78 | 12 | +0.09% | +0.45 | +0.06 |

### Farm-exposed stocks (DE, AGCO, CTVA, FMC): greener crop assumed good news

Earnings filed July-November, latest public NDVI anomaly. Trade: long when z >= +0.5, short when z <= -0.5, 20 days after entry, excess over SPY, 2.5% cost.

| Period | Events | Corr z/reaction | Corr z/20d | Trades | Mean net | t |
|---|---|---|---|---|---|---|
| 2017-21 | 36 | -0.28 | +0.01 | 31 | -2.16% | -2.26 |
| 2022+ | 34 | -0.12 | +0.22 | 15 | -2.17% | -1.26 |

### Input and processor stocks (CF, MOS, NTR, ADM, BG): sign not assumed, shown for completeness

Earnings filed July-November, latest public NDVI anomaly. Trade: long when z >= +0.5, short when z <= -0.5, 20 days after entry, excess over SPY, 2.5% cost.

| Period | Events | Corr z/reaction | Corr z/20d | Trades | Mean net | t |
|---|---|---|---|---|---|---|
| 2017-21 | 30 | +0.19 | +0.06 | 24 | -3.41% | -1.56 |
| 2022+ | 32 | -0.09 | +0.42 | 14 | -0.66% | -0.32 |

## Study B: open-pit mine activity (Sentinel-2)

1716 scene pairs across 8 mines, 134 mine-quarters, 97 matched earnings events.

Activity z vs the mine's own previous four quarters; more activity expected to be good news.

| Period | Events | Corr z/reaction | Corr z/20d | Trades | Mean net | t |
|---|---|---|---|---|---|---|
| 2017-21 | 24 | -0.12 | -0.07 | 15 | +2.79% | +0.58 |
| 2022+ | 73 | -0.15 | +0.26 | 48 | -1.81% | -1.12 |

## Verdict

**No edge.** The imagery works, the market has already priced it.

- Crop NDVI tracks the national corn yield miss well (correlation +0.77 over 2005-2024), so the signal is real.
- It does not pay. Corn futures move the wrong way after a green reading (net -1% per 16 days both periods). Soybeans have the right sign (+1.8% in 2000-14, t 2.1; +0.6% in 2015+, t 1.3) but only 10-12 years each, the effect shrank, and it is one of three futures tested, so it is not significant after allowing for that. Wheat is nothing.
- Farm stocks: NDVI anomaly does not predict earnings reactions (correlations -0.28 then -0.12, wrong sign) and the long-short is negative after 2.5% costs in both periods. Input and processor stocks: nothing either.
- Mines: Sentinel-2 ground-movement activity does not predict the owner's earnings reaction (correlation -0.12 then -0.15; trade +2.8% in sample, -1.8% out of sample, neither significant). 97 matched events across 8 mines is thin, and a mine is only one slice of a company's earnings.

Caveats: events are only those in the PEAD study (liquid US names, 2017 onward), so stock samples are 30-70 events per cell. Corn yields were entered by hand from USDA final figures to 2024. Mine boxes were chosen by eye on imagery; Bagdad, Toquepala and Rochester gave few clear scenes. Survivorship in the ticker list as in the PEAD study.
