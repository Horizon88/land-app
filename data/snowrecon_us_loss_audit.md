# Western US land loss audit

**3,079 window and cell records across six states and 30 decks.** The strongest documented cap effect is Schweitzer, Idaho. Its 35 over-limit combinations involve 33 lots covering 11,286.77 acres. The original screen already represented these lots separately. The loss was the chance to judge them together.

Across the archive, 65 layouts failed only the steepness test. None has evidence that both routes avoid the steep pixels. The audit records 392 measurements within 5 m below a cutoff. These are measurements across layouts and studies, not distinct sites.

## Fifteen windows for adjoining-lot review

These are leads for the next search. No window has a verified new pass. Start with the listed parcels, check every neighbor and compare one to three lots together, with a maximum of five. Check the upper terrain, return and road connection as one site.

| Rank | Seed county | Window | Cap review ac | Steep review ac | Masked ac | Seed parcel IDs |
|---:|---|---|---:|---:|---:|---|
| 1 | Boundary, ID | panhandle / Selkirk | 1,066.83 | — | 245.60 | RP61N01W190010A + RP61N01W195560A |
| 2 | Shoshone, ID | panhandle / Pine Creek | 803.78 | — | 109.83 | 47N02E290200 + 47N02E300200 |
| 3 | Bonner, ID | panhandle / Schweitzer | 11,286.77 | — | — | RP58N02W042400A + RP59N02W330001A |
| 4 | Shoshone, ID | idwy-assemblies-3 / SWP-ID-1E115E3371E8C449 | — | 3,677.13 | 3,277.92 | 44N07E070200 + 44N07E080200 |
| 5 | Skamania, WA | orwa-assemblies-2 / 269 | — | 6,666.91 | 1,311.18 | 10050000210000 + 10050000220300 |
| 6 | Shoshone, ID | idwy-assemblies-3 / SWP-ID-EF9B24CBCF9F1D87 | — | 1,290.85 | 1,112.75 | 43N07E010200 + 44N07E360200 |
| 7 | King, WA | orwa-assemblies-2 / 328 | — | 2,849.59 | 675.74 | 0221109001 + 0321109001 |
| 8 | Shoshone, ID | id-sweep / 276 | — | 562.90 | 562.90 | 44N07E180200 |
| 9 | Cowlitz, WA | orwa-assemblies-2 / 250 | — | 1,030.78 | 324.70 | EV2901001 + EV3201001 |
| 10 | Teton, WY | idwy-newsites / SWP-WY-BFAF0E64D0270CE7 | 343.11 | — | 301.25 | 45132630000300 + 45132620000500 |
| 11 | Teton, WY | idwy-newsites / SWP-WY-CAEFD228E5F94934 | 296.56 | — | 296.56 | 45132620000400 + 45132710001000 |
| 12 | Pierce, WA | pnw-sweep / 308 | — | 640.42 | 64.42 | 0718201000 |
| 13 | King, WA | orwa-assemblies-3 / 328 | — | 1,717.40 | 61.92 | 0321099001 + 0421099001 + 1021099001 |
| 14 | Albany, WY | idwy-newsites / SWP-WY-C2903F38C85021BD | 58.73 | — | 58.73 | 13781831000100 + 13781830300100 |
| 15 | Albany, WY | idwy-newsites / SWP-WY-574AE3DC1CA05E32 | 18.38 | — | 18.38 | 13781830300200 + 13781830300300 |

A dash means not recorded. Edge and narrow-overlap recoverable acres and same-title split counts are unknown for every ranked window. Acreage covers the window evidence, which can span multiple counties or layouts. The seed county applies to the listed starting lots. Overlapping windows must not be added. The [machine-readable audit](snowrecon_us_loss_audit.json) gives the exact measurements, parcel links, gate outcomes, input hashes and missing fields.

## What the records support

* **Area cap.** In #172, an archived single or pair with at least 145 m relief establishes eligibility before the area test. We reconstructed only its two- or three-lot combinations with other archived members in the same zone, using the original 20 m shared boundary and 2,000,000 m² cutoff in UTM 11N. Selkirk and Pine Creek each had two such exclusions. Counts are lower bounds because discarded lots were not archived.
* **Lot limits.** At five high-point or eight directed lots, the audit looks for private neighbors on documented links of at least 20 m. It excludes every lot already represented in any saved layout of that seed. The cap review area here covers those neighbors only. Other seeds may already use them. These records cannot prove why each neighbor was omitted.
* **Edges.** #219 reported 3, 5 and 8 outside records in cells 309, 310 and 328. That test preceded the private-land check. Their tenure and acreage remain unknown. A zero is used only for an explicit empty pool or explicit zero counters.
* **Public overlap.** No archived conflict established both state-listed private status and a strip no wider than 5 m. The twelve #225 conflicts lack widths. The seven #309 records have intersection areas, which cannot establish width. #296 and #297 also retain exclusions without both tests.
* **Steepness.** A favorable result requires all other gates and mapped cat and return lines that both avoid pixels over 35°. A feasible route flag is insufficient. Steep-only footprints are review acreage. The #213 cache preserves first failures without proof of other gates. No steep or overlap recovery is confirmed.
* **Ranking.** Proven area-cap combinations come first. Within that group and then among other review leads, rank by the acreage intersecting stored elevation masks, then by total union acreage. Missing mask coverage ranks after positive evidence and stays unknown. Shared seed IDs are skipped within a county. Areas use WGS84 geodesic unions of saved polygons. ID and WY masks also exclude mapped public and tribal interiors, while PNW masks contain high ground. These are the available elevation proxies. They do not prove continuous relief.
* **All five causes.** Each record carries area and parcel count, with `not_recorded` for missing attribution. The ranked list separates observed exclusions (`acres_by_cause`) from land verified recoverable (`recoverable_acres`), which remains unknown throughout. Other gates count identifiable failed layouts. Acreage stays unknown when shared lots prevent addition. The close-call ledger retains exact measurements from 145 m up to but excluding 150 m and their shortfalls. Different sweeps and shadow rows remain separate. Outside-grid records are retained for coverage only.
* **Limits.** None of the parcel allow-lists authorizes personal grouping data for this replay. Split counts remain unknown. Public agency categories cannot establish common title. For every lead, title type, exchange constraints, mapped easements, winter access, sale status and lidar verification remain open. Obtain 1 m verification where available before any pass. This audit reads saved evidence only and changes no decisions.

## Coverage and reruns

Rerun the source PRs below for missing evidence. Save the actual rejected members, cutoff reason and lot area before each filter, the private classification and overlap width, and both route traces with steep-pixel intersections. The audit itself never performs these field checks.

| Source | PRs | Windows | At layout limit | Steep-only layouts | Within 5 m measurements |
|---|---|---:|---:|---:|---:|
| id-sweep | #221 | 391 | 0 | 1 | 1 |
| idwy-assemblies-2 | #246 | 38 | 15 | 0 | 7 |
| idwy-assemblies-3 | #251 | 160 | 10 | 13 | 25 |
| idwy-newsites | #256 | 135 | 43 | 0 | 1 |
| payette | #214 | 7 | 0 | 3 | 3 |
| mtid-gaps | #226, #278 | 482 | 0 | 3 | 240 |
| wyoming | #186 | 15 | 0 | 0 | 4 |
| panhandle | #172 | 11 | 0 | 0 | 6 |
| wy-sweep | #217, #297 | 498 | 0 | 0 | 1 |
| wy-ranch | #208, #296 | 5 | 0 | 0 | 1 |
| wave2 | #163 | 13 | 0 | 0 | 0 |
| utah | #167 | 11 | 0 | 0 | 1 |
| rich | #196 | 4 | 0 | 0 | 1 |
| plateaus | #183 | 9 | 0 | 0 | 0 |
| nevada | #162 | 15 | 0 | 0 | 2 |
| nv-sweep | #218, #233 | 368 | 0 | 0 | 0 |
| nvca-assemblies | #241 | 6 | 0 | 0 | 0 |
| nv-shadow | #279 | 24 | 0 | 0 | 44 |
| r0-newcells | #309 | 2 | 0 | 0 | 0 |
| carson | #173 | 3 | 0 | 0 | 0 |
| pnw-sweep | #219 | 418 | 0 | 1 | 3 |
| pnw-recovery | #230 | 6 | 0 | 0 | 0 |
| orwa-assemblies-2 | #250 | 12 | 0 | 43 | 9 |
| orwa-assemblies-3 | #258 | 22 | 0 | 1 | 0 |
| wa-west | #213 | 8 | 0 | 0 | 3 |
| south-cascades | #184 | 5 | 0 | 0 | 0 |
| warners-east-cascades | #170 | 6 | 0 | 0 | 6 |
| central-cascades | #189 | 11 | 0 | 0 | 0 |
| east-or | #164 | 94 | 0 | 0 | 20 |
| or-gaps | #225 | 300 | 0 | 0 | 14 |

Source snapshot `afeb88aec670e2302ea2cdaf13105b581ef03822`. Run `python scripts/snowrecon_loss_audit.py` with the #213 queue and results cache to reproduce the extra first-failure rows. No network calls. The disk log is in the JSON.
