# Plan: free non-image signals for earnings

Question: can free "alternative attention" data predict an earnings surprise, or the return after it?
Each candidate must have free, point-in-time history deep enough to cover several years of quarterly
announcements, or it is dropped.

## Which sources survive

| source | free history? | decision |
|---|---|---|
| Website traffic (SimilarWeb, Semrush, Alexa) | No. Paid only; Alexa closed in 2022; Tranco ranks are top-site lists without visit counts for most companies. | Use **Wikipedia pageviews** as the free stand-in: daily views per article since July 2015, public API, no key. |
| App store ranks (Sensor Tower, data.ai, Appfigures) | No. Apple and Google only publish today's charts; history is paid. | Dropped. |
| Shipping AIS | Partly. NOAA MarineCadastre has free US coastal AIS to 2023, but it is vessel positions, not company volumes. Linking ships to a listed company's sales needs a paid ownership/charter database, and port TEU totals are monthly aggregates for whole ports. | Dropped as a company earnings signal. |
| Google Trends | Yes in principle (weekly back to 2004), but the API refuses cloud and GitHub IPs (HTTP 429) and returns only scaled 0-100 values per query. | Try a small consumer-brand sample through a browser on a home connection; drop if it cannot be fetched reliably. |

## Test design (fixed before running)

- Events: the liquid US earnings announcements (8-K Item 2.02, 2017 onward) from the PEAD study, `reports/pead_events.csv.gz`.
- Mapping: company to English Wikipedia article through Wikidata's SEC CIK property (P5531).
- Signal, known 3 days before the filing: abnormal attention = log views over the 28 days ending 3 days before the filing, minus log views over the same 28 days a year earlier (year on year removes seasonality). Second variant: last 91 days versus the previous 91 days.
- Targets: (1) the earnings announcement return (close before the filing to the first close after, minus SPY), traded by buying before the announcement; (2) 20- and 60-day excess returns after the post-announcement entry.
- Quintiles with breakpoints from the previous 91 days of events only. In sample 2017-21, out of sample 2022 onward.
- Rule judged: long the top attention quintile, net of realistic costs (0.4% round trip for these liquid names) and the house 2.5%. Also the top-minus-bottom spread before costs.
- Edge only if the out-of-sample long beats SPY net of costs with t above 2, and the in-sample sign agrees.
