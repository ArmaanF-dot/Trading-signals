# World event feeds

`python run.py events` (workflow `events`, every six hours) collects free, keyless public data into `data/events/events.csv` (append-only, one row per event id) and writes the last seven days to `signals/events.json`, which Baco's **World** tab shows.

| Feed | Source | What is kept |
|---|---|---|
| Earthquakes | USGS 4.5+ day feed | M5.5+ anywhere, or M4.5+ inside an exposure zone |
| Severe weather | NOAA/NWS active alerts (US) | Extreme alerts, or exposing alert types in TX, LA, FL, CA |
| Fires and storms | NASA EONET | Open wildfires updated in the last 3 days (older ones only if in a zone), tropical storms |
| Satellite fires | NASA FIRMS | Optional: needs a free `FIRMS_MAP_KEY` GitHub secret; 20+ detections inside a fire-relevant zone |
| News | GDELT DOC API | Four keyword queries (sanctions, supply disruption, cyber, trade), 10 headlines each, titles only |
| Sanctions | OFAC SDN list, UK OFSI list | OFAC has no dates, so new entries are found by diffing `data/events/ofac_ids.txt` (first run is baseline only). UK: designated in the last 30 days |

## Ticker links
`edge/eventfeeds/exposure.py` holds a small hand-made map: circles around chip fabs, Gulf Coast refineries, Cushing, copper belts, Pilbara, California utilities, Florida insurers and Alberta oil sands; US states for NWS alerts; and a few company names for headlines. A link means "assets nearby", never a view on direction. **None of it has been backtested.** Because `events.csv` keeps timestamps and links, the history can be tested later (for example quake near a zone against the next-day return of its tickers) before anything becomes a signal.

## Notes
- No Osiris code is used. Everything here is built from the public APIs above. No personal data, people lookups or scanning.
- Secrets: only `FIRMS_MAP_KEY`, through GitHub Secrets. The repo is public.
- GDELT is slow and sometimes returns errors; a failed query is skipped and logged.
