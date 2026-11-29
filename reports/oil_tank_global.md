# Global oil storage from free radar (Sentinel-1), and oil prices

**Verdict: No edge: the global radar storage index does not predict next month's oil price, even before UK costs.**

Following the Cushing retest, where radar backscatter over floating-roof tanks tracked fill, we read every free Sentinel-1 pass since 2016 over the tanks at major storage hubs. Most hubs publish no free stock numbers, so the index uses none: each tank's seasonal pattern is removed per radar orbit, readings are scaled, averaged across the hub's tanks (weighted by how much each moves with the rest, so stray objects count for little) and flipped (more radar bounce means a lower, emptier roof). Tanks were found automatically in Sentinel-2 images.

## Hubs

| Hub | Tanks found | Radar passes used | From | Orbits |
|---|---|---|---|---|
| Cushing, Oklahoma | 285 | 403 | 2016-01 | 1 |
| Houston Ship Channel | 305 | 1036 | 2016-01 | 4 |
| St James, Louisiana | 114 | 574 | 2016-01 | 4 |
| Rotterdam (Europoort/Maasvlakte) | 179 | 1851 | 2016-01 | 4 |
| Fujairah | 96 | 1059 | 2016-01 | 4 |
| Singapore (Jurong) | 136 | 585 | 2016-01 | 2 |
| Qingdao (Huangdao) | 51 | 607 | 2016-02 | 4 |
| Ningbo-Zhoushan | 37 | 375 | 2016-01 | 2 |

## Does an index built without stock data track real stocks?

| Hub | Checked against | Passes | Corr, levels | Corr, 3-month changes |
|---|---|---|---|---|
| Cushing, Oklahoma | EIA Cushing stocks | 403 | 0.90 | 0.76 |
| Houston Ship Channel | EIA Gulf Coast crude stocks | 1034 | 0.05 | 0.06 |
| St James, Louisiana | EIA Gulf Coast crude stocks | 574 | -0.10 | 0.15 |

Cushing is the clean test (EIA counts exactly those tanks). The Gulf Coast check is loose: EIA's number covers refineries and terminals across five states, not one tank farm. Singapore, Fujairah, Rotterdam and the Chinese ports have no free matching stock series, so their indices are unchecked.

Global index: average of the non-Cushing hubs, months with at least three hubs (131 months).

## Does it predict oil prices?

Rule fixed in advance: if the global index rose over a month (stocks building), short for the next month; if it fell, long. Costs charged on each position change.

| Asset | Period | Corr with next month's return | Gross a year (t) | Net, low cost (t) | Net, UK retail (t) |
|---|---|---|---|---|---|
| Brent | All | 0.03 | -11.2% (-0.6) | -12.0% (-0.7) | -31.3% (-1.8) |
| Brent | 2016-2020 |  | -48.5% (-1.5) | -49.3% (-1.5) | -69.1% (-2.2) |
| Brent | 2021-2026 |  | 20.3% (1.1) | 19.5% (1.1) | 0.8% (0.0) |
| WTI | All | 0.01 | -0.7% (-0.1) | -1.5% (-0.1) | -20.8% (-1.5) |
| WTI | 2016-2020 |  | -33.8% (-1.4) | -34.6% (-1.4) | -54.4% (-2.2) |
| WTI | 2021-2026 |  | 27.2% (1.8) | 26.4% (1.7) | 7.7% (0.5) |

Same-month correlation (index change vs that month's Brent return, not tradeable, a sanity check): -0.11.

Each hub alone, index change vs next month's Brent return:

| Hub | Months | Corr |
|---|---|---|
| Cushing, Oklahoma | 127 | -0.03 |
| Houston Ship Channel | 129 | -0.08 |
| St James, Louisiana | 127 | 0.06 |
| Rotterdam (Europoort/Maasvlakte) | 129 | 0.10 |
| Fujairah | 129 | 0.02 |
| Singapore (Jurong) | 129 | -0.03 |
| Qingdao (Huangdao) | 115 | 0.01 |
| Ningbo-Zhoushan | 129 | 0.05 |

## Reading it

- Free radar can see tank fill without any training data where it can be checked (Cushing), so a worldwide fill gauge is possible for free, which is the interesting part.
- It does not turn into a price signal: oil prices already reflect storage reported by EIA, IEA, Insights Global (ARA), Enterprise Singapore and FEDCom (Fujairah), and paid satellite firms (Kayrros, Orbital Insight, Ursa) sell sharper versions of the same thing to funds every week.
- Monthly passes over seven hubs are a small sample; a correlation under about 0.15 with ~120 months is indistinguishable from noise.

Data: Sentinel-1 RTC and Sentinel-2 L2A from Microsoft Planetary Computer; EIA Cushing and Gulf Coast crude stocks, Brent and WTI spot. Rebuild with `python scripts/oil_tanks_global_fetch.py`.
