# Summit CD-728 + CD-729 · Rule 10 unresolved

[Phone review](../../docs/snowrecon_us/ut101/index.html) · [Dossier](../../docs/snowrecon_us/discretion-ut/summit-CD-729.md) · [24 comparisons](comparisons.md) · [Return evidence](review.json) · [Request meter](disk.json)

## Operating reference parcels · 1 January 2027

Rebuilt the 72 incomplete 2024 observations and reproduced the 48 alternate matches to complete records from #659. Among the remaining 24, UGRC LIR geometry and Summit County’s two affordable housing parcel layers supplied 19 Park City and one Deer Valley entity comparison. No match. Four Deer Valley observations lacked a serial. A unique polygon match covering at least 99% of both shapes could not be confirmed. The 24 mailing checks remain incomplete. The observation numbers are local to each area.

[Regional intersections](regional.json) use operating OpenSkiMap polygons and 2025 county boundaries. LIR supplies geometry only. Its counts differ from the 2024 county assessment. Woodward’s five Summit comparisons were already complete. [Supplemental reference layers](supplement.json) supplied 293 complete comparisons out of 302 observations in the Wasatch Q4 2022 layer and eight out of ten in Morgan TaxParcelQuery, including Snowbasin and Wasatch Peaks Ranch. No match. Coverage is partial. A zero count cannot clear a site. These observations are separate from the 24.

## Control and improvements

| Check | Evidence | Outcome |
|---|---|---|
| Recorded group | One 2024 ranch entity across the nine lots | Current parent, leases and development control unresolved |
| IRS Utah extract | 13,283 records, including social clubs | No matching name or mailing tuple |
| EDGAR full-text | efts.sec.gov · HTTP 403 | Unresolved, no retry |
| Utah registration | Earlier HTTP 403 | Unresolved |
| Official operating limits | No authoritative boundary established | Unresolved |

[County, UGRC and footprint evidence](control.json). The plat test requires both a recorded subdivision and an operating link. Building evidence is a flag only. NAIP is an imagery date, not confirmation of a structure.

| Lot | Plat | Resort link | County improvement value | UGRC houses / area | Microsoft m² | NAIP | Built on | High value |
|---|---|---|---|---|---:|---|---|---|
| CD-728 | No | No | Zero | Blank | 0 | 2024-07-10 | None detected | No |
| CD-729 | No | No | Zero | Blank | 164.58635378562792 | 2024-07-10 | Conflicting | No |

## Access from the return

[Crossing ledger](winter.json) · [Title and sale evidence](title.json)

| Segment | Length m | Crossings | Winter treatment |
|---|---:|---:|---|
| Straight gap to TIGER | 822.3593132908078 | 6 | unknown |
| S1400 local road | 230.90031556578643 | 1 | unknown |
| S1500 vehicle trail | 48.00445635359393 | 2 | unknown |

The sub-nanometre difference from the #659 endpoint gap is projection rounding. The straight line tests crossings only. The TIGER graph disconnects before reaching UDOT winter maintenance. All 1101.2640852101881 m lack verified winter service. The county Official Roads layer lies within 12 m of 57.7081202787726 m of the gap. Roads in Summit County overlaps parts of the gap and both mapped segments. Neither layer nor the road classification layer provides winter treatment. No crossing has verified rights. No authorization was found. Legal access remains unresolved.

Summit County’s Public Works and agenda pages returned 404. Utah Public Notice searches for each parcel and winter maintenance found no matching Summit County notices. No commission minutes establishing plowing were verified. The UDOT public page returned 403 and the static MVUM archive timed out. The UDOT GIS check used the public snow network. See the dated page and search outcomes in the return evidence.

## Reproduction

Extend the [v21.00 environment](../ut100/README.md) with data/ut101. Use a fresh .west/nv90 with the ut101-scratch marker. Keep shared caches. Use catalog101 and other101 for public schema discovery, refs101 then spatial101 for the 24 comparisons, regional101 and supplement101 for regional coverage, and control101 for the pair. Respect recorded access denials. Never retry a denied lookup to obtain a different result. Run site101 title, site101 road and roads101 sequentially. Use pages101 with the page URLs recorded in review.json, then minutes101 for read-only public notice search. publish101 exports the tables and removes the marked scratch. Run data/s2p90/calibrate90.py, the scoped pytest suites and node tests/ut101_browser.cjs.

Cache’s 20 incomplete observations and Ruby’s steep review remain unresolved in the [status ledger](../../docs/snowrecon_us/manual-batch/ut-nv.md). No new reference source was identified for Cache. Neither site was queried or remeasured. No changes to claims, tiers, shared gates or scores.
