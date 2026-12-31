# Utah M1 review · 2026-12-31

Snapshot on #584 at 62b95cde. M1 on, module 0105f964. No tier, score or claim changes. [Cards](../../docs/snowrecon_us/discretion-ut/index.html) · [Cache dossier](../../docs/snowrecon_us/discretion-ut/cache-16-014-0002.md)

## Decision ledger

The [review](review.json) preserves every comparison index, path, original verdict and shortfall, plus the exact station list, own R0, native route and exposure measurements and seven travel distances for each sorted lot set. Every base has an intermediate shortfall and a steep warning. The cat and return lines avoid sustained steep cells in all eleven. No ownership-qualified extension reaches 150 m. Both candidate arrays are empty.

| County | Observations | Sets | Shortfall range (m) | Additional hold |
|---|---:|---:|---:|---|
| Davis | 4 | 2 | 1.780029296875–1.780029296875 | ownership_unverified |
| Iron | 4 | 4 | 0.818603515625–0.818603515625 | ownership_unverified |
| Weber | 5 | 5 | 2.576416015625–2.576416015625 | mixed records, PAD-US, incomplete mailing |

- Davis uses the contacts in ut72 and exact pair and trio in gate74d/reported. Adding 040580021 leaves 148.219970703125 m. Iron uses the native UT-IRON-D-0316-0319-0000 capacity ledger. Both measured pair supersets add D-0342-0000-0000 and stay at 149.181396484375 m. Neither county assessor was retried after HTTP 403. Defer further combinations until identity can be verified.
- Weber first compared every member and both original anchors to five excluded records. No positive match. 230070009 lacks a complete tuple and differs from 230070012. No addition can make those records identical. The original pair and all four measured extensions retain 147.423583984375 m on the own floor 2176.0444945730264 m. The historical anchor floor was 2179.640532180987 m. Resolve duplicate 009 geometry using the recorded adjoining area. The 1597.014448159588 m PAD-US width alone stops the boundary check. Other layers skipped on that lot remain unknown. See boundary.json for all adjoining contacts and replay.json for native windows.
- Cache retains the singleton alongside all 30 extensions and keeps four exclusions separate. The earlier negative comparison against known controls did not cover two additional operating-area parcels. Exact double matches and actual mapped run intersections now hold the whole block. OpenSkiMap alone cannot distinguish an independent lessor from a resort affiliate. See affiliation, coverage, overlap, flags and probes for scope and limitations. Zero Cache County records outside that jurisdiction gives no clearance.
- East Humboldt rechecked TNM and 15 public 3DEP directories. No new tile. Retain #584's missing 113341 centres on both layouts. Original LAZ supports 527 and 663 respectively by project, below 99%. No fill, 0.5 m substitution or cross-project splice.

## Reproduction

From the repository root use the #584 geospatial environment and shared SnowRecon caches. Offline checks need no new acquisitions.

```sh
export PYTHONPATH=scripts:data/snowrecon_us_ak64:data/snowrecon_us_mask70:data/ut71:data/ut72:data/gate74d:data/gate76d:data/nv78:data/ut81
python -m pytest -q data/ut81 data/nv78 data/gate76d tests/test_search_gate2.py tests/test_regate74.py
node tests/ut81_browser.cjs
```

Live acquisition order in data/ut81 is source81, geometry81, weber81, boundary81, aff81, reference81, overlap81, flags81, diligence81 (access, title, sales separately), east81, publish81. Keep probes.json to avoid any registry retry. The acquisition meter uses df before requests and counts streamed bytes under .west/ut81. Summary in review.json. The access step uses the shared Utah roads archive. Never persist raw assessor or mailing responses. Remove only this run's scratch after checks.
