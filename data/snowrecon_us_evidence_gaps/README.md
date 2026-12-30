# US site evidence review, 30 December 2026

**No new R0 clearance.** The closest mapped winter service among the reviewed R0 lidar confirmations with zero mapped easement overlap was 4,889.926349499156 m away for Summit County, Utah, `UT-SUMMIT-PP-59--PP-67-A-X`. The next two were `CW-MT-06090614101010000` at 5,075.433875747347 m and `MT-1390A200499FB8C7` at 5,585.5400934119325 m. These are modelled approaches. Winter passability, access rights, plowing on the approach and recorded restrictions remain open. No listing point matched in the local snapshot.

| State | Distinct sites | Reserved or excluded | Fully evidenced in this review |
| --- | ---: | ---: | ---: |
| ID | 93 | 51 | 0 |
| MT | 52 | 23 | 0 |
| UT | 46 | 40 | 0 |
| WA | 31 | 16 | 0 |
| CA | 7 | 0 | 0 |
| NV | 4 | 3 | 0 |
| WY | 3 | 1 | 0 |
| OR | 2 | 1 | 0 |

The inventory joins 694 qualifying published rows across 238 connected sites. A shared lot within a state joins groups transitively. The representative favours R0, then tier, fewer lots and ID. A result belongs to its measured layout only. R2 remains shadow only. Exclusions include prior claims, active forest-edge work and the Montana follow-up. Alaska has a separate access-only inventory of 512 cards including ten from #359. One Idaho shadow variant, `R2-ID-RP57N03W011502A-RP57N03W020301A`, now has its own travel entry. Its two-lot footprint stays separate from the larger three-lot assembly. The active card shows both sets of distances.

The shared lidar registry has 38 claims for the exact representative layouts checked, including coverage and retry statuses. The 16 adjoining comparisons share seed lots with these claims. Their results remain in the ledger and on the cards. An added lot alone carries no claim for a combined measurement.

## What changed

Of 103 unreserved sites, 65 had prior evidence. The 38 new site checks found 28 terrain failures, two R2 shadow confirmations, one empty TNM coverage result and seven retry cases. The two shadow confirmations were `R2-NV-8090013` and `R2-WA-58111.9001-58112.9002`. Neither changes R0.

For the 24 near and discretion representatives, 227 touching or overlapping cadastral records yielded 61 single-addition comparisons. The rest have a reason in the ledger. Ownership comparisons stay in memory. Contiguity alone cannot establish shared control. Five combinations clearing the terrain check require boundary review. The 13 remaining combinations yielded eight lidar failures, two retries and three overlapping Truckee terrain confirmations. Three additional R2 shadow combinations fell within discretion at 10 m. Both Montana combinations failed on lidar. Washington P51096 with P51087 needs a usable COG. The plan names all three and gives their exact margins. The three Truckee confirmations have 7.62–12.09% mapped easement overlap and unknown winter access. They are not independent new leads.

For Valley County `RP17N02E150005`, the 1 m source on a 3 m analysis grid gave a 103.243896484375 m intermediate return, 46.756103515625 m below the minimum. Adding either `RP17N02E100006` or `RP17N02E143005` separately left that return unchanged. Routes and slopes can differ from coarse screening because the routing method also changes.

## Follow-up on the ten unresolved layouts

The original nine retries and P51096 with P51087 covered seven sites and three adjoining comparisons. Each received three attempts on USGS S3 and three on USGS RockyWeb using identical 1 m products, tile paths and bounds. Nine had no usable cloud-optimized GeoTIFF. The Montana site `FSE-46-MT-41533525347E27CA` had incomplete coverage. All ten are listed as unreachable in the plan for future acquisition. None yielded a new measurement, clearance or tier change. No new site qualified for due diligence.

The retry meter recorded 4,413,030 bytes against 2 GiB. Free disk started at 10,412,527,616 bytes, reached a sampled minimum of 9,123,876,864 and ended at 9,434,345,472. The ledger records the product URLs, errors and bounds for every attempt. To repeat after the initial audit, run `python scripts/snowrecon_gaps_finish.py /external/empty-scratch /external/access-cache` with the hash-verified #322 snapshots. The Idaho variant remains shadow only. Its airstrip and public airport are each 6.9 km away, the nearest airline airport 101.7 km, the major airport 434.2 km and the closest population centre 6.9 km. These are straight-line distances.

## Limits and replay

The [ledger](../snowrecon_us_evidence_gaps.json) includes the input revisions, measured windows, proposed classifications, exact gate margins, network and overlay sources. The [retry list](plan.json) includes non-COG and incomplete surfaces. Only an index decision can establish absent coverage. The meter covers TNM requests and 1 m range reads. No area-wide search ran.

A complete review requires verified winter, ownership, easement, deed, listing and summary evidence as well as lidar and travel distances. Zero mapped overlap is limited to the layers checked. Consult county recorders about title, land exchanges, conservation terms and public road rights. Check commercial use permits with USFS before relying on public terrain. Verify listing availability separately.

Run `python scripts/snowrecon_evidence_gaps.py /path/to/empty-external-scratch` with the pinned PR commits in local Git, the existing geospatial dependencies, Chrome and Playwright. Live source revisions may change. The offline tests use only committed results. Published tiers and voting IDs stay in their original decks.
