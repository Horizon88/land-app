# Bitterroot · 31 December 2026

[Phone cards](index.html) · [All layouts](report.json) · [Handoff](handoff.json) · [Near misses](near.json)

**One discretion review, no new pass or lead.** Idaho County RP38N14E270010A returned 147.969970703125 m on ID NorthCentral D22, short by 2.030029296875 m. All six other gates cleared. Seven stations gave r² 0.5594354141336145 and a 1440.6985506877672 m floor. The site has 398.07903720285776 m of supported vertical and 6.17648701798106 days of capacity. Both the cat route and descent avoid sustained steep terrain. The footprint has 2.707111602701894% above 35°, a longest steep section of 59.183766184073555 m and 15,123 m² of modelled avalanche exposure above the return.

[The second check within 5 m](verify.json) found two same-record neighbours, RP38N14E234810A and RP38N14E350012A. Each touches only at a point with 0 m shared edge and 0 m² overlap. Neither can extend a continuous layout. Maximum overlap widths with public land were 1.0530831288973812 m on PAD-US, 1.053246696016144 m on SMA and 0.044701567217301307 m on IDL. Public overlaps were clipped before measurement.

The recorded class is timber or resource company. No improvement or high-value flag. The closest mapped ski feature was 7423.202051773903 m away. Affiliation remains unresolved. Check operator and parent relationships, official boundaries and subdivision plats. NCED and pinned PAD-US 4.0 easements each showed 0 m². Without statewide verification, terms remain unknown. Deed or land-swap restrictions need instrument review. The nearest TIGER road was 305.50376453043015 m away and the return end was 700.6680473727479 m from a road. Legal access and winter maintenance need recorded rights and plow records. Sale status needs a current listing check. No outreach.

Getting there in straight-line kilometres — airstrip 30.5, public airport 30.5, airline airport 56.9, major airport 359.2, town 46.7, 50k centre 58.4 and 100k centre 226.2.

## Coverage

The [initial Idaho ledger](initial.json) has **0 untouched windows and 12 partial windows** after #573 and #582. The Salmon River, Sawtooth, Boise and Payette margins had no outstanding terrain windows. All 12 partial northern grids were [replayed](border.json). There are still 10,394,154 missing cells across grids including overlapping halos. None are inside Idaho. Replaying the finite graph yielded 563,079 origins. No interpolation across voids. Both [county retries](retry.json) returned. The Valley lines were already covered by public polygons. Three private intersections on the previously unavailable Blaine path require separate parcel follow-up. They were outside the Bitterroot lidar allocation.

[CAL-SG-YC](calibration.json) recovered the trio with steep review and excluded Yellowstone Club last. The shared module matches 0105f964. M1 is enabled. The hint and the return bottom never clip the terrain graph. The existing #567 scanner used 244 complete 12 km cores, each with a 3 km halo. Terminal cells determine county after tracing. Upper checks use provisional node floors. Only a clipped layout's own fit can qualify it.

| Scope | S2/S3 paths | Prior circles | PAD public | Parcel queries by path | Private edge roots | Expanded roots | Blocks | 1 m blocks | 1 m layouts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ravalli MT | 11,846 | 2,260 | 9,401 | 185 | 74 | 6 | 5 | 1 | 1 |
| Idaho County ID | 28,261 | 0 | 27,699 | 562 | 81 | 58 | 54 | 9 | 12 |

[MT paths](MT.json.gz) and [ID paths](ID.json.gz) retain ranks, bottom coordinates in EPSG:5070, private lengths, edge distances and reasons. The [prior ledger](citations.json) references MT-2, MT-10 and BR layouts in [#575](../ravalli75/report.json) and the 80 private parcel corridors in the four [#579 circles](../park77/report.json). No repeat measurement. [All 519 M1 sets](excluded.json) were excluded, including additions. No tier, scoring or claim changes.

[Montana](MT-parcels.json) and [Idaho](ID-parcels.json) use object IDs to join the paths and [neighbours](neighbours.json). Idaho County's Parcel_ID was blank on the initial sample. Its PS_PAR_15 supplied the public parcel key. The screen used the Bitterroot, Clearwater and Nezperce units of PAD-US. It carried preliminary qualified and near-miss anchors through 305 directed neighbour checks on 74 parcels. Exact normalized ownership comparisons stayed in memory. Continuous one-to-three-lot options were compared as single sites. Of 85 layouts, 12 had parcel holds, four failed the 5 m public-overlap screen, two lacked confirmed forest contact and 54 remain in reserve. Two reserves cross operating Nordic trails. The areas shown are 25 m trail buffers. The linked ski area is point-only and does not verify resort boundaries.

The ten lidar slots prioritized the qualifying Ravalli block, qualifying multi-lot options and then the highest associated S2 median-adjusted drops. This is partial coverage. The [run log](run.json) records the 2019 Ravalli project, Idaho source windows, hashes, zero missing required cells, pixel-identity checks, disk minima and separate transfer meters. Each layout has native 1 m coverage including 5 m around it. The route grid is 3 m. Forest highs require a native cell within 5 m of both PAD-US and SMA. The Ravalli return was 56.86328125 m. The [#591 five-station comparison](../west79/index.html#MT-847C2E2DD83EEFA5) remains a floor near miss at 145.01220703125 m.

The operating screen checks OpenSkiMap polygons, runs and lifts, operating names, Idaho and Montana IRS names and mailing tuples, county descriptions and improvement and million-dollar flags. Non-club exempt records alone never trigger. None of the 13 measured layouts has official clearance.

[Kenai inventory](kenai.json) preserves #584's 1,281 qualifying M2 footprint fits. Its catalog envelope returned zero USGS products. Neither DGGS candidate intersected the footprint union. Each row retains zero hits and AK-0 unverified pending US-runner AWDB equivalence. No mosaics or passes.

## Reproduction

Use the project geospatial environment with shared SnowRecon caches, Git objects for the listed PRs, a C++17 compiler and a fresh SNOW_NEIGHBOUR_WORK directory. The live APIs may change. Run from the repository root, with a compatible SDK selected. Individual transfer runs stay under 2 GiB. Preserve all shared tiles.

```sh
set -e
export SNOW_NEIGHBOUR_WORK="$(mktemp -d)"
for step in controls inventory schedule east west scan lines parcels assess presort rings idl merge_layers plans select screen; do
  python scripts/snowrecon_bitterroot80.py "$step"
done
python scripts/snowrecon_bitterroot80.py native 0
python scripts/snowrecon_bitterroot80.py native 1
for step in measure verify archive border replay_border retry blaine ak publish; do
  python scripts/snowrecon_bitterroot80.py "$step"
done
python -m pytest -q tests/test_bitterroot80.py tests/test_search_gate2.py
node tests/bitterroot80_browser.cjs
```
