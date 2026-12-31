# Inland parcel comparisons · 31 December 2026

**No new lead.** Kootenai stays at discretion on the published floor. Park has no qualifying easement alternative. Both Missoula footprints need boundary review. This audit uses the requested 15–25° route comparison from #475, separate from live CR-B scoring. It changes no score, tier, claim or gate.

| Frozen rank | Neighbours | Result |
|---|---:|---|
| 21 Kootenai | 10 | Parent 148.89697265625 m, 1.10302734375 m short. No extension reaches 150 m. |
| 25 Park | 10 | 92 connected layouts across eight same-block lots. Lowest coverage 99.97993000778811%. |
| 29 MT-O139 | 10 | PAD-US depth 620.418034587347 m. Boundary review. |
| 30 MT-O184 | 8 | Montana public lands depth 6.421368063082289 m. Boundary review. |
| 53 Lewis | 8 | Missing 1,461,103 of 2,695,171 required 1 m cells. |
| 59 Carson City | 9 | County zoning and plats unverified. Three stations. No terrain run. |
| 64 Bonner | 9 | Club affiliation unresolved. Five stations. No terrain run. |
| 65 Clearwater | 12 | 12 measured, one four-lot reserve. Best return 79.864013671875 m, 70.135986328125 m short. |
| 66 Lewis | 14 | All 5,140,754 parent cells missing. Each single also lacks coverage. |
| 68 Bonner | 8 | Club affiliation unresolved. Five stations. No terrain run. |
| 69 Idaho | 9 | Best pair RP15N04E180605 + RP15N04E182405 returns 110.4522705078125 m, 39.5477294921875 m short. |

## Follow-ups

Kootenai’s [county ledger](../snowrecon_us_rank21_30/21-ID-Kootenai.json) has two parent blocks. The [parent](../snowrecon_us_rank21_30/21.diagnostic.json) remains intact. Replayed land geometry and IDL coverage accompany the existing boundary decisions. The input raster matches [the six original windows](../snowrecon_us_rank21_30/21.windows.json) by array hash. A fresh fit has five stations. Only this explicit comparison uses the published 1319.7895291099082 m floor across alternatives. Of 14 layouts, five include 48N01E280100 with a 5.283088533034221 m public overlap. None of the eligible additions reaches within 5 m of forest. Single 48N01E215000 ties the parent return but has only 1.959046535414374 days of capacity.

Park’s parent remains near_total at 99.99994222688278%. For every whole lot and connected union up to five lots, compare the largest individual percentage from Montana, NCED and PAD-US 4.0 easements in EPSG:5070. Never add layers. The 31 parent-containing layouts bottom out at 99.99259618839882%. The wider search includes adjacent-only configurations. Single 49034205201010000 is least covered. None meets the strict under-5% prerequisite for a new terrain run. Mapped coverage does not establish easement terms.

Missoula uses the DNRC parcel boundary as reference. Depth is maximum inward penetration. Width is twice the largest inscribed radius in a contiguous overlap, computed by inward buffering to 0.000001 m numerical tolerance. This precision describes calculations, not surveyed accuracy. DNRC neighbours classified as government have zero area intersection. Montana Public Lands provides an independent state comparison. The BLM envelope queries identified public features 27 and 462 plus private feature 1069. Fetching the public geometries individually succeeded after the combined service returned HTTP 500. #475 used a combined mask, so its depth can differ slightly from a separately projected source.

| Parcel | Source | Depth m | Width m |
|---|---|---:|---:|
| MT-O139 | PAD-US | 620.418034587347 | 1240.8360582636756 |
| | BLM SMA | 1.2259355365655353 | 1.2259350131652083 |
| | Montana Public Lands | 1.7880618555926406 | 1.791405613369169 |
| MT-O184 | PAD-US | 5.556833227802059 | 5.580588728869046 |
| | BLM SMA | 4.676246728525744 | 4.6962288071669915 |
| | Montana Public Lands | 6.421368063082289 | 6.432231110317625 |

## New ranks

The [site ledger](sites.json) includes the initial gaps, exact lot keys, contacts, source-specific evidence and unrounded measurements. County and statewide comparisons use in-memory tokens only. Washington and Nevada have no verified groups. Lewis checks use independent footprint masks on losslessly verified native tiles. No PDAL or coarse fill. Idaho uses 1 m windows, retaining four- and five-lot alternatives as reserves. Rank 69 cites the [exact parent](../snowrecon_us_lidar_pending_west.json) by site key. Rank 65 is distinct from the prior seven-lot claim.

Overpass failed. Local OSM extracts for Idaho and Nevada covered 45 and 25 tagged areas respectively. No polygon or piste-member intersection was found. Bonner zoning matched four and five features respectively, with no resort flag or plat intersection. Carson's county endpoints failed and unrelated maintenance zones were excluded. Affiliation remains unknown for all three. Proximity alone cannot establish exclusion. No new lead was promoted. Deed terms, winter access, sale status, built-on and assessed-value flags require separate verification for alternatives.

[Handoff](handoff.json) lists additions for diligence. [Sources](sources.json) records disk checks, per-run transfer logs, conservative range reservations and tile identities. The largest run used 1,055,337,155 bytes. Shared caches were preserved.

## Verification

Run node tests/inland_replay.cjs --check, python -m pytest tests/test_inland.py tests/test_rank_nw.py and node tests/inland_browser.cjs. The browser check asserts the new lines and the previous #475 lines at both widths, including Keep, Pass and pins.

For a dated replay, set INLAND_WORK to an empty directory and run python scripts/snowrecon_inland.py --nevada-pbf PATH with the [Nevada extract](https://download.geofabrik.de/north-america/us/nevada-261230.osm.pbf), the shared Idaho PBF, PAD-US and weather, road and travel caches. Both OSM hashes are recorded under rule10. The replay checks for changed contacts, floors, map evidence and card text. The Carson endpoint failure is recorded as a historical result. Request logs and free space vary by run.
