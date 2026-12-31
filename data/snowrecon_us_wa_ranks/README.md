# Washington ranks 12, 31 and 33

**No extension closes Snohomish’s 10.5 m shortfall.** All 15 extensions give the same 139.5 m return as the [#472 parent](../snowrecon_us_rank_nw/sites.json). The miss exceeds 5 m discretion. Lewis remains pending. No new lead, tier, claim or ranking change.

| Rank and parcel | Contacts (edges + corners) | Layouts including parent | R0 stations | Required parent cells missing, including 5 m buffer | Result |
|---|---:|---:|---:|---:|---|
| 12 · 27082500100100 | 4 + 4 | 16 | 9 | 0 / 2,570,283 | Parent retained |
| 31 · 034760000000 | 5 + 4 | 31 | 14 | 2,551,494 / 2,551,494 | All pending lidar |
| 33 · 034792000000 | 5 + 3 | 31 | 16 | 916,359 / 1,968,620 | All pending lidar |

## Ownership and boundaries

The [Snohomish service](https://gismaps.snoco.org/snocogis/rest/services/cadastral/tax_parcels/MapServer) returned application errors three times, with 2 s and 5 s backoff. [Lewis County](https://maps.lewiscountywa.gov/) publishes parcels_NoOwner.zip. Its [parcel search](https://parcels.lewiscountywa.gov/) leads to a separate disclaimer. Neither guessed county REST directory returned a service. The statewide Current Parcels layer supplies geometry and parcel identifiers but no ownership comparison. All 75 extensions are geometric comparisons with ownership unverified. No ownership group inferred.

The [ledger](sites.json) records all direct contacts, the prior gaps and every connected parent combination through five lots. Prefer one to three lots. Four and five are reserves. Corners cannot connect. Public land is removed before measurement. Two narrow Snohomish strips remain eligible after clipping, at 3.516451908076328 m and 0.02998330079700732 m depth. Parcel 27093000100100 overlaps by 2,445,746.13654123 m² at 778.5669425685808 m depth. All eight combinations containing it require boundary review. The seven other extensions also fail return. The boundary-review lot reaches 1282.9395751953125 m at 0.1712661442195884 m from forest. Among the remaining additions, forest-edge cells on 27082400100100 and 27083600100100 reach 1255.0203857421875 m and 1027.7850341796875 m respectively, below the parent's 1281.244140625 m edge cell.

## Coverage and replay

The [rank replay](ranking.json) uses b9b95575. The cached 60 km GHCN USS station fits met n ≥ 6 and r² ≥ 0.4 before mosaicking. The Snohomish native 2016 tile matches #472 pixel for pixel. The exact parent result is reused. Lewis uses its own TNM footprints, with Central Wildfire D22 first and Western South 2016 filling gaps. No inference from FSE-289, point-cloud substitution or coarse fallback. Each pending row records missing and required cells, road gap, floor fit and travel distances. The [transfer log](sources.json) includes seven tile proofs and per-request free bytes. Total recorded transfers were 1,147,387,962 bytes. Minimum recorded free space was 62,716,731,392 bytes.

[Handoff for UsaD](handoff.json) covers every addition. Owner class, deed restrictions, easements, winter road status, sale status, improvements, assessed value and resort affiliation remain unverified. No promotion before diligence.

Run node tests/wa_ranks_replay.cjs --check, python -m pytest tests/test_wa_ranks.py tests/test_rank_nw.py and node tests/wa_ranks_browser.cjs. A fresh acquisition uses scripts/snowrecon_wa_ranks.py with an empty WA53_WORK directory and the shared snow, road and access caches. Recheck county availability separately before replaying the historical ownership findings.
