# Broadwater · last 13 layouts · 1 January 2027 UTC

The final 13 rows of the #727 queue complete the 56 combinations. The native USGS 1 m grid reproduced A, A+B and A+B+H. A+B+H remains primary at 224.04833984375 m return, 340.79615208920313 m to mapped road and 16.549615801234065 days. Road proximity establishes no access right.

Seven layouts meet the terrain thresholds without a steep warning. Five require steep review. A+C+J has 138.06644071161963 m vertical above its own floor, short by 11.93355928838037 m. No discretion was used.

- [Results](results.json) retain the #689 unrestricted stops and each own-footprint fit. Four unrestricted starts were 2.5263786105383588 m below the floor. Filtering the endpoint set by start elevation before selection gives 181.16845703125 m return and 352.89999161346134 m to road. Both selected endpoints match the native route. Use the selected cells and stop distance together.
- [Exposure](flow.json) groups D8 sources by route segment. The nearest avalanche forecast zone is 45,804.62 m from the primary. Avalanche safety remains unresolved.
- [Evidence](evidence.json) records three connection timeouts each for EDW, MVUM and the FSGeodata Clearinghouse. Ten GLO section searches returned interactive pages without verified documents. Four readable broker pages yielded no exact identifiers. Patent reservations, current restrictions, winter service and sale status remain unknown.
- BLM type 232113 has one authorized record dated 1966-02-26. The union covers 7,746,330.824543144 m² of A+B+H. The agency describes “Withdrawn lands in Federal ownership”. Neither that description nor 43 USC § 1702(j) establishes application to these private lots. The order text and applicability remain unknown.
- [Run](run.json) records the grid hash, controls and disk checks for 106 requests totalling 188,735,162 bytes. The other sites are read-only controls.

Rebuild the [report](../../docs/snowrecon_us/report-ready/mt-43159405-163.md) offline from the repository root with `PYTHONPATH=scripts:data/gate76d python scripts/snowrecon_mt163.py report`. Run `python -m pytest -q tests/test_broadwater116.py` and `node tests/mt163_browser.cjs` in the GIS and Playwright environment. The report uses the frozen public ledgers without repeating service requests.
