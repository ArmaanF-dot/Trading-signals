# UK investment trust wind-downs: does buying the discount pay?

*Free data only: AIC price and asset-value pages from the Internet Archive, announcements from Investegate. Code in `edge/trusts/`.*

**Answer: no.** Buying after a wind-down was announced earned about 0% over the next 12 months, against +11% for other trusts.

## The idea

Many UK trusts trade below the value of what they own. When a board decides to sell everything and hand back the cash, that gap should close, so buying after the announcement looks like buying a pound for 75p.

## Wind-downs

- 26 trusts whose board proposed or confirmed a wind-down from October 2022 to June 2026, including ones that have since gone.
- Buy at the first archived price after the announcement (up to three months later, usually a few weeks).
- Every capital return found in the announcements is counted, with the ordinary dividends that could be read.
- Costs: 3% for the round trip (spread and stamp duty). The median quoted spread on these trusts was 2.2%.

| | Trusts | 12-month return | Other trusts | Difference after costs | Median difference | Beat other trusts |
|---|---|---|---|---|---|---|
| All with 12 months of data | 23 | 0% | +11% | -14% | -10% | 30% |
| Discount under 30% at entry | 14 | +4% | +10% | -10% | -10% | 29% |
| Discount of 30% or more | 9 | -6% | +12% | -21% | -12% | 33% |
| Leaving out the two worst | 21 | +6% | +11% | -8% | -9% | 33% |

The difference after costs has a t-statistic of -2.4 and a 95% range of -25% to -4% from resampling. Many of these trusts overlap in time, so the true uncertainty is wider.

Why it fails: the stated asset value is often wrong. 7 of the 26 have lost more than a quarter of the purchase price to date (VSL, SIHL, DGI9, AERI, HGEN, CHRY, SEIT), mostly holders of renewable energy, digital infrastructure, venture or loan assets that sold for much less than their book value or could not be sold. Trusts with easily sold assets started from small discounts, so there was little to gain.

| Trust | Announced | Bought | Discount before | Discount at entry | 12 months | Other trusts | To date |
|---|---|---|---|---|---|---|---|
| Starwood European Real Estate Finance (SWEF) | 2022-10-31 | 2023-01-24 | -10% | -15% | +8% | 0% | +23% |
| NB Global Monthly Income Fund (NBMI) | 2022-11-21 | 2023-01-24 | -7% | -9% | +4% | 0% | +6% |
| VPC Specialty Lending Investments (VSL) | 2022-12-22 | 2023-01-24 | -29% | -16% | -11% | 0% | -36% |
| RM Infrastructure Income (RMII) | 2023-09-06 | 2023-09-29 | -26% | -21% | +19% | +14% | +3% |
| Symphony International Holdings (SIHL) | 2023-09-25 | 2023-09-29 | -53% | -38% | -35% | +14% | -33% |
| Triple Point Energy Transition (TENT) | 2023-12-13 | 2023-12-18 | -43% | -32% | +14% | +9% | +16% |
| abrdn Diversified Income and Growth (ADIG) | 2023-12-14 | 2023-12-18 | -30% | -26% | +2% | +9% | +10% |
| Downing Strategic Micro-Cap (DSM) | 2023-12-28 | 2024-02-28 | -16% | -7% | +7% | +10% | +7% |
| Digital 9 Infrastructure (DGI9) | 2024-01-29 | 2024-02-28 | -70% | -83% | -43% | +10% | -65% |
| abrdn Property Income Trust (API) | 2024-05-14 | 2024-05-24 | -37% | -30% | +19% | +9% | +19% |
| abrdn European Logistics Income (ASLI) | 2024-05-20 | 2024-05-24 | -25% | -26% | +3% | +9% | +10% |
| GCP Asset Backed Income (GABI) | 2024-05-29 | 2024-07-19 | -24% | -17% | -5% | +10% | -3% |
| Riverstone Credit Opportunities Income (RCOI) | 2024-08-08 | 2024-08-29 | -15% | -18% | +3% | +14% | +7% |
| Aquila European Renewables (AERI) | 2024-09-12 | 2024-09-19 | -23% | -22% | -27% | +15% | -51% |
| Residential Secure Income REIT (RESI) | 2024-10-03 | 2024-11-08 | -30% | -32% | +5% | +14% | +1% |
| Menhaden Resource Efficiency (MHN) | 2024-12-20 | 2025-01-16 | -31% | -13% | +6% | +17% | +6% |
| Schroders Capital Global Innovation Trust (INOV) | 2025-01-31 | 2025-02-13 | -48% | -51% | +64% | +17% | +67% |
| Weiss Korea Opportunity Fund (WKOF) | 2025-02-27 | 2025-03-18 | -6% | -4% | +16% | +13% | +16% |
| LMS Capital (LMS) | 2025-03-13 | 2025-03-18 | -58% | -54% | -4% | +13% | -18% |
| Riverstone Energy (RSE) | 2025-05-20 | 2025-06-23 | -36% | -26% | +19% | +17% | +20% |
| VH Global Energy Infrastructure (ENRG) | 2025-05-23 | 2025-06-23 | -45% | -29% | +8% | +17% | -8% |
| Hydrogen Capital Growth (HGEN) | 2025-07-30 | 2025-07-31 | -69% | -68% | -78% | +15% | -78% |
| Life Science REIT (LABS) | 2025-09-19 | 2025-10-31 | -47% | -44% | +8% | +8% | +8% |
| Chrysalis Investments (CHRY) | 2025-12-19 | 2025-12-29 | -35% | -31% |  |  | -45% |
| SDCL Efficiency Income (SEIT) | 2026-04-09 | 2026-04-24 | -52% | -51% |  |  | -33% |
| Schroder European Real Estate (SERE) | 2026-06-24 | 2026-06-30 | -40% | -35% |  |  | -6% |

## Mergers and reconstructions

24 trusts that disappeared within 400 days of announcing a merger. The median discount was 8% before and 7% at the first price afterwards. The mean price change from there to the last price was -0.9%, before costs and dividends. Nothing left to earn.

## Simply buying the cheapest trusts

Every trust sorted into fifths by discount on each archive date, then 12-month total return.

| Fifth | 1 (biggest discount) | 2 | 3 | 4 | 5 (smallest) |
|---|---|---|---|---|---|
| Mean return | 8.5% | 6.6% | 13.4% | 10.9% | 7.4% |

The cheapest fifth beat the dearest by +1.1% a year before costs, on 58% of dates. The windows overlap heavily. No usable edge.

## Limits

- Prices come from about 66 dates, so entry and exit are approximate. Buying within hours or days of an announcement is not tested.
- Trusts with no Investegate page are missing. Home REIT and Asian Energy Impact Trust are left out because their shares were suspended or had no later price; both were bad outcomes, so including them would not help.
- Some SWEF, NBMI and INOV redemption sizes are worked out from share counts, Residential Secure Income's payout in LIVE shares is valued at the market price at the time, and a few ordinary dividends are missing. That could understate the wind-down return by a few points, not by the size of the gap.
- Other trusts' returns include dividends while they traded, and use the last price for the ones that vanished.
- Holdings that are still being wound down are valued at the latest price.
