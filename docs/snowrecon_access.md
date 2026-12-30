# Getting there

Expand the travel summary on a Plot Swipe card to see airports, runways and population centres. Choose **Sort by airline distance** to reorder the current deck. Keep, Pass, comment pins and R0 results use the original plot identity.

Distances are WGS84 ellipsoid geodesics in kilometres from the centroid of the published footprint, including all parts of an assembly. Different footprints sharing an ID use deck-specific records. The Hokkaido terrain lead RB-001 has no polygon and explicitly uses its marker. The Sweet Grass terrain comparison keeps the original card’s origin when comparing other lots. Searches stay within the country of the plot. No public-road departure point has been verified for routing, so no driving distances or times are shown.

## Airport definitions

* [OurAirports](https://ourairports.com/data/) airports and runways, public domain, 30 December 2026. The search includes small, medium and large airports and excludes closed facilities, heliports and seaplane bases. Runways use the longest reported open land runway where available. Missing lengths and surfaces are unknown.
* [FAA NASR](https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/2026-12-24), effective 24 December 2026. Matching uses facility identifiers within 5 km. FAA operating status, public or private use and runway records take precedence. Active FAA-only land fields can also qualify. Unmatched strips have unverified access. Private strips require permission. No facility contact data is published.
* Scheduled service uses the OurAirports flag at public airports. In the US it also requires NASR scheduled carrier evidence or inclusion in the [FAA CY 2025 commercial service table](https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger). This can miss new or small commuter services. Check current schedules before travel. US major airports are the large and medium hubs in that table.
* Japan uses the [MLIT airport classification](https://www.mlit.go.jp/koku/15_bf_000310.html) as of 1 September 2026. Major means all 28 designated 拠点空港 including New Chitose. The public search also includes local civil and joint-use airports in the search regions. Other strips, including military and agricultural fields, carry no assumption of public access.

## Population centres

* US towns are populated incorporated places, using [Census Vintage 2025](https://www.census.gov/programs-surveys/popest/data/tables.html) estimates and [2025 Gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html) internal points. Unincorporated communities are outside this population series.
* Japan uses municipalities in the [2020 Population Census](https://www.stat.go.jp/data/kokusei/2020/kekka.html), 1 October 2020, table 1-1, and main municipal offices from [MLIT P34](https://nlftp.mlit.go.jp/ksj/gml/datalist/KsjTmplt-P34.html), 2014. Office locations may have moved.
* The 50,000 and 100,000 thresholds are inclusive. A city can qualify in several categories.

## Sweet Grass check

From MT-4794AFC2C63919B1 (45.94129, −110.26870), Crazy Mountain Ranch US-4073 is 17.7 km away. Its runway and access are unknown. Big Timber K6S0 is 27.0 km (5,285 ft asphalt) and Mission Field KLVM is 30.3 km (5,701 ft asphalt). Bozeman KBZN and Billings KBIL are 71.1 and 134.9 km away. Both are small hubs. Boise KBOI is the nearest qualifying major hub at 540.2 km.

Gazetteer points give Clyde Park 26.9 km, Big Timber 27.5 km, Livingston 37.9 km, Bozeman 67.4 km and Billings 134.3 km. Distances to downtown landmarks may differ.

## Rebuild

Use the repository Python requirements plus openpyxl 3.1.5, Chrome and Playwright for Node. Keep source archives outside the checkout. The [manifest](../scripts/snowrecon_access_sources.json) pins URLs and SHA-256 digests. Review any changed upstream files before updating the manifest and dates.

    python scripts/snowrecon_access.py /path/to/access-sources --fetch
    python scripts/check_snowrecon_access.py
    python -m pytest tests/test_snowrecon_access.py
    node scripts/snowrecon_access_inventory.cjs

Omit --fetch for an offline rebuild. The inventory uses the actual local app registry, including lazy decks, rejected examples, decision evidence and alternative assemblies. The SnowRecon CI Node job fails on missing or stale IDs and exercises the phone and desktop layouts. The page reads one static JSON file. Each plot record alternates destination indexes and tenths of a kilometre for the nearest strip, two public airports, two scheduled airports, major hub, three towns and the two population thresholds.
