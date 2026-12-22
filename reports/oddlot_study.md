# Odd-lot tender offers

*Free data only: SEC EDGAR filings and Yahoo daily closes. Code in `edge/oddlot/`.*

## The idea

When a company buys back its own shares through a tender offer it usually pays above the market price. If too many shares are offered, large holders are scaled back, so the gap does not close. Many offers accept holders of fewer than 100 shares in full. A 99-share position therefore gets the whole offer price. The profit is capped at a few hundred dollars a deal, which is why funds leave it alone.

## What was tested

- 231 issuer tender offers (form SC TO-I) from 2001 to 2026 that give odd lots priority, by companies that still have a ticker, with a readable price and a Yahoo price history.
- Rule: buy 99 shares at the first close after the filing if the lowest price the company can pay is at least 1% above that close, then tender. 57 offers qualify.
- Costs: $6 a deal (commission and currency conversion for a UK account). No spread cost is added because entry is at the close.
- Base case pays the final price in the last amendment, or the floor price where that could not be read. The cautious case sells in the market after expiry whenever the final price could not be read, and whenever the amendment mentions a termination.

## Result

| Period | Deals | Per year | Median outlay | Mean profit, base | Won | Mean profit, cautious | Median annualised, base |
|---|---|---|---|---|---|---|---|
| 2001 to 2026 | 57 | 2.2 | $1,064 | $89 | 93% | $59 | 38% |
| 2001 to 2015 | 31 | 2.2 | $1,867 | $93 | 94% | $94 | 38% |
| 2016 to 2026 | 26 | 2.5 | $792 | $86 | 92% | $18 | 37% |

Total base-case profit over the whole period is $5,101 (cautious $3,368). Buying the same shares and not tendering made $420, so the gain comes from the tender, not from the stocks rising.

Final price confirmed from the last amendment in 86% of the qualifying deals; 1 flagged as possibly terminated; larger holders were scaled back in 32%.

### By year

| Year | Deals | Profit, base | Profit, cautious |
|---|---|---|---|
| 2001 | 3 | $246 | $276 |
| 2002 | 1 | $-168 | $-168 |
| 2003 | 2 | $199 | $199 |
| 2005 | 1 | $142 | $142 |
| 2006 | 3 | $240 | $240 |
| 2007 | 3 | $124 | $124 |
| 2008 | 1 | $320 | $320 |
| 2010 | 3 | $489 | $489 |
| 2012 | 4 | $616 | $616 |
| 2013 | 2 | $142 | $142 |
| 2014 | 1 | $138 | $138 |
| 2015 | 7 | $382 | $382 |
| 2016 | 1 | $8 | $8 |
| 2017 | 4 | $12 | $-21 |
| 2018 | 3 | $314 | $314 |
| 2019 | 2 | $37 | $37 |
| 2020 | 1 | $792 | $792 |
| 2021 | 4 | $310 | $-95 |
| 2022 | 3 | $225 | $79 |
| 2023 | 3 | $419 | $319 |
| 2025 | 1 | $5 | $5 |
| 2026 | 4 | $112 | $-967 |

### Dutch auctions

In a Dutch auction the company sets a price range and pays one clearing price. Across 134 auctions with a confirmed final price, that price was on average +3.6% against the entry close (median +3.1%), and above the entry close in 78% of them. An odd-lot holder who tenders at the lowest price is paid that clearing price. These figures leave out auctions whose final price could not be read, so treat them as a lead, not a result.

### Every qualifying deal

| Filed | Ticker | Type | Floor | Entry | Gap | Final read | Price after | Profit, base |
|---|---|---|---|---|---|---|---|---|
| 2001-04-16 | RNST | fixed | 23.00 | 21.00 | 9.5% | 23.00 | 25.45 | $192 |
| 2001-05-09 | TISI | fixed | 3.00 | 2.90 | 3.4% |  | 3.30 | $4 |
| 2001-09-10 | LTC | fixed | 5.75 | 5.18 | 11.0% | 5.75 | 6.05 | $50 |
| 2002-09-23 | LTC | fixed | 8.50 | 8.05 | 5.6% | 8.50 | 6.41 | $-168 |
| 2003-02-07 | GABC | fixed | 20.00 | 18.86 | 6.0% | 20.00 | 17.06 | $107 |
| 2003-05-20 | OSBC | fixed | 42.50 | 41.51 | 2.4% | 42.50 | 42.45 | $92 |
| 2005-05-13 | CFFI | fixed | 41.00 | 39.50 | 3.8% | 41.00 | 40.70 | $142 |
| 2006-01-11 | CIVB | fixed | 23.00 | 21.75 | 5.7% | 23.00 | 22.23 | $118 |
| 2006-03-10 | AN | fixed | 23.00 | 21.74 | 5.8% | 23.00 | 22.27 | $119 |
| 2006-11-06 | CLRO | fixed | 4.25 | 4.15 | 2.4% | 4.25 | 4.32 | $4 |
| 2007-03-28 | CVS | fixed | 35.00 | 34.16 | 2.5% | 35.00 | 35.94 | $77 |
| 2007-04-17 | OSBC | fixed | 30.00 | 29.43 | 1.9% | 30.00 | 28.69 | $50 |
| 2007-06-29 | HDSN | fixed | 1.12 | 1.10 | 1.8% | 1.12 | 1.22 | $-4 |
| 2008-06-17 | URI | dutch | 22.00 | 21.71 | 1.3% | 25.00 | 17.80 | $320 |
| 2010-06-18 | CACC | fixed | 50.00 | 49.00 | 2.0% | 50.00 | 52.65 | $93 |
| 2010-07-06 | FIS | dutch | 29.00 | 27.55 | 5.3% | 31.00 | 26.50 | $336 |
| 2010-12-15 | CPRT | fixed | 38.00 | 37.33 | 1.8% | 38.00 | 39.94 | $60 |
| 2012-05-25 | JAKK | fixed | 20.00 | 18.14 | 10.3% | 20.00 | 16.42 | $178 |
| 2012-06-01 | CACC | fixed | 84.45 | 80.12 | 5.4% | 84.45 | 93.10 | $423 |
| 2012-11-07 | IRIX | fixed | 4.10 | 3.98 | 3.0% | 4.10 | 3.81 | $6 |
| 2012-11-30 | UTSI | fixed | 1.20 | 1.05 | 14.3% | 1.20 | 1.06 | $9 |
| 2013-04-05 | CPS | fixed | 43.00 | 42.00 | 2.4% | 43.00 | 42.90 | $93 |
| 2013-04-26 | HLIT | dutch | 5.75 | 5.69 | 1.1% | 6.25 | 6.19 | $49 |
| 2014-03-14 | IVT | dutch | 6.10 | 5.04 | 21.0% | 6.50 | 5.08 | $138 |
| 2015-02-17 | FREVS | fixed | 23.00 | 22.20 | 3.6% | 23.00 | 21.50 | $73 |
| 2015-04-28 | NTPIF | fixed | 5.50 | 5.12 | 7.4% | 5.50 | 5.18 | $32 |
| 2015-05-18 | APLE | dutch | 19.00 | 18.80 | 1.1% | 19.00 | 18.82 | $14 |
| 2015-06-02 | GNL | fixed | 10.50 | 9.23 | 13.8% | 10.50 | 8.26 | $120 |
| 2015-06-30 | CCEL | fixed | 3.25 | 3.02 | 7.6% | 3.25 | 2.86 | $17 |
| 2015-08-20 | HNNA | fixed | 25.00 | 24.57 | 1.8% | 25.00 | 23.40 | $37 |
| 2015-08-24 | JOE | fixed | 18.00 | 17.03 | 5.7% | 18.00 | 19.41 | $90 |
| 2016-05-23 | GAIA | fixed | 7.75 | 7.61 | 1.8% | 7.75 | 7.80 | $8 |
| 2017-02-03 | SPRS | fixed | 1.43 | 1.37 | 4.4% |  | 1.10 | $-0 |
| 2017-04-06 | GECC | dutch | 11.50 | 11.32 | 1.6% | 11.50 | 10.75 | $12 |
| 2017-08-25 | PRPH | fixed | 2.30 | 2.23 | 3.1% | 2.30 | 2.07 | $1 |
| 2017-11-20 | PRPH | fixed | 2.30 | 2.25 | 2.2% | 2.30 | 2.14 | $-1 |
| 2018-08-15 | IVT | dutch | 2.00 | 1.50 | 33.3% | 2.10 | 1.80 | $53 |
| 2018-09-05 | ALCO | fixed | 34.00 | 33.60 | 1.2% | 34.00 | 32.82 | $34 |
| 2018-09-14 | BLBD | fixed | 28.00 | 25.65 | 9.2% | 28.00 | 19.10 | $227 |
| 2019-05-29 | BMNM | dutch | 2.00 | 1.91 | 4.7% | 2.00 | 2.12 | $3 |
| 2019-06-26 | HQI | fixed | 6.00 | 5.60 | 7.1% | 6.00 | 7.29 | $34 |
| 2020-01-14 | XBIT | dutch | 30.00 | 24.94 | 20.3% | 33.00 | 12.97 | $792 |
| 2021-05-28 | MTEX | fixed | 26.00 | 25.55 | 1.8% | 26.00 | 29.20 | $39 |
| 2021-08-13 | GTIM | fixed | 4.60 | 4.37 | 5.3% | 4.60 | 4.99 | $17 |
| 2021-10-12 | IVT | dutch | 25.00 | 23.52 | 6.3% | 25.00 | 23.98 | $141 |
| 2021-11-04 | AAMI | fixed | 31.50 | 30.29 | 4.0% |  | 27.41 | $114 |
| 2022-08-29 | PLTK | fixed | 11.58 | 10.75 | 7.7% |  | 10.11 | $76 |
| 2022-09-12 | ADT | fixed | 9.00 | 8.38 | 7.4% | 9.00 | 8.46 | $55 |
| 2022-11-22 | BBXIB | fixed | 10.00 | 9.00 | 11.1% | 10.00 | 9.50 | $93 |
| 2023-05-11 | PMCB | fixed | 3.25 | 3.06 | 6.2% |  | 2.24 | $13 |
| 2023-08-01 | TNET | fixed | 107.00 | 103.68 | 3.2% | 107.00 | 111.65 | $323 |
| 2023-11-20 | BBXIB | fixed | 8.00 | 7.10 | 12.7% | 8.00 | 8.69 | $83 |
| 2025-04-08 | SQFT | fixed | 0.68 | 0.57 | 19.3% | 0.68 | 6.25 | $5 |
| 2026-02-10 | YEXT | dutch | 5.75 | 5.53 | 4.0% | 5.75 | 4.72 | $16 |
| 2026-09-24 | UTMD | fixed | 75.00 | 74.18 | 1.1% |  | 70.02 | $75 |
| 2026-11-30 | SEER | dutch | 2.05 | 1.83 | 12.0% |  | 1.94 | $16 |
| 2026-12-18 | GTE | dutch | 9.95 | 9.84 | 1.1% |  | 4.14 | $5 |

## Limits

- Only companies with a ticker today are included, so offers by firms that later delisted are missing.
- Prices and outcomes are read from filings by pattern matching. The base case assumes an offer completed unless the last amendment says otherwise. Check each live deal by hand before trading it.
- Entry is the close after the filing. Many offers are announced by press release a few days before the filing, and some gap had already closed by then.
- The broker has to pass the odd-lot election through. Some set their own earlier deadline or charge a corporate-action fee.
- Some offers exclude holders who bought after the announcement from odd-lot priority only if they hold through a nominee in a way that splits a larger position; a single 99-share holding is the standard case.
- US tender proceeds above cost are a capital gain for a UK holder, but a few offers are treated as dividends for withholding. Read the tax section of each offer.
