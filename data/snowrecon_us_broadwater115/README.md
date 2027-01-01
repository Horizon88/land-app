# Broadwater · public evidence and remaining layouts

[Phone comparison](../../docs/snowrecon_us/report-ready/mt-43159405-163.html) · [Tables](../../docs/snowrecon_us/report-ready/mt-43159405-163.md) · [Earlier survey and alias key](../snowrecon_us_broadwater114/README.md)

A+B+H remains the primary layout. The five-lot A+B+C+H+I comparison has more capacity and crosses the site-level steep review threshold. Both retain clear tracks. Neither adds a lot outside the ten-lot desk survey. Both stop at the northern pair’s endpoint.

- [Evidence](evidence.json) includes every PLSS intersection and the DNRC surface intersections for the adjoining ring. The N aliases follow sorted parcel keys. Survey geometry precision differs slightly between the lot and surrounding-ring exports. Tiny overlay areas do not establish title. MLRS withdrawal areas are unions. The federal status polygons are separate from MSDI administrative boundaries. No areas from different designations were added.
- The public GLO page required an interactive search. No matching document was available in the [limited extract](../snowrecon_us_sale_title/glo.json). No patent image, patentee class, reservation or current instrument is asserted. Prior denied endpoints were left alone. The four readable listing pages were checked against exact cadastral or assessor identifiers in memory. A page without a match cannot rule out a sale.
- The mapped approaches use the [previously measured gaps and crossings](../snowrecon_us_broadwater114/evidence.json). TIGER paths and crossed lot classes were checked again. MLRS path metres refer to the TIGER portion. The straight gaps lie inside A and B respectively. A highway grant does not establish access from a side road. National EDW, MVUM and the FSGeodata catalog timed out twice. No bounded service was discoverable through the catalog. The bounded alternate road layers and district PDF search yielded no road-of-record determination.
- [Layouts](layouts.json) follows the [original inventory](../snowrecon_us_broadwater114/inventory.json) order by requested recoveries, both anchors, up to three lots, higher vertical bound, larger area and key. Two controls count against the 20-replay cap. The 13 queued bounds are estimates only. The 18 measurements use the hash-checked USGS native grid and the exact 3 m stop search. The primary choice includes the earlier options, preferring clear tracks without a site-level warning before comparing capacity within the one-to-three lot group.
- [Flow](flow.json) contains segment-by-segment D8 evidence. Original controls are retained. The primary, five-lot alternative and each new measurement were traced individually. The report groups only identical segment arrays. The avalanche forecast distance uses the nearest point on the union of surveyed lots. Forecast gaps and missing observations cannot establish safety.
- [Run](run.json) records pre-request disk checks, response outcomes and total metered bytes. The shared caches were preserved. Isolated scratch was removed. No workflows, scoring, discretion records or Japanese settings changed.

## Reproduce offline

Use the SnowRecon GIS environment and the committed ledgers. The live acquisition helpers document the dated checks. Do not repeat denied listing or agency requests.

```sh
export PYTHONPATH=scripts:data/gate76d
python scripts/snowrecon_mt163.py report
python -m pytest -q tests/test_mt163.py tests/test_broadwater114.py tests/test_broadwater115.py
node tests/mt163_browser.cjs
```
