# Idaho and Washington · parcel-edge replay

[Phone cards](index.html) · [All 4,216 ledger entries](diff.json) · [Per-lot widths and depths](sources.json) · [Run log and counts by PR](summary.json)

No new lead. These counts refer to historical ledger entries. Several ledgers discuss the same land. No change to claims, tiers, scores or the shared gate modules.

## Idaho and Washington replay

The comparison covers 4,086 entries from the older ledgers, 82 from [the corrected SE Idaho run](../se103/comparison.json) and 48 preserved exclusions from [Clearwater County](../../../data/id102/review.json). There were **83 newly eligible for lidar**, 1,752 still over 5 m, 2,376 with unchanged eligibility and five unresolved supplemental holds. “Unchanged eligibility” refers to entry into this lidar queue, even where the boundary description changed. “Retained footprint” records a geometry check only. Older terrain measurements stay in their original ledgers.

For the 4,086 older entries we reacquired 607 lot outlines by county and parcel key, using a single export per county for all layouts. Lewis key 034780000000 matched two features. Only the one matching the original 1608521.0433343332 m² was used. Depth and width are measured separately against every original lot in EPSG:5070. The pinned #668 function retains both dimensions through 5 m inclusive. PAD-US fee, BLM SMA, tribal boundaries and the IDL private complement in Idaho are independent. Wider or deeper cuts are for survey review only. County outlines supply the parcel boundary. Join [source measurements](sources.json) and [map checks](checks.json) by county and lot. The 82 SE layouts use the linked comparison and the 48 existing exclusions keep their source references.

For prior S2-P layouts we intersected each recorded path with the corrected union, retained whole paths only and checked the matching upper test on the same ranked path. Own-footprint snow fits follow. The 85 preliminary matches came from fragmentation holds. Adams had unresolved adjacency and a USGS timeout. RP38N14E270010A remains operating land review in all three references because the same record occurs on land crossed by ski runs. It cannot advance. The remaining 79 Valley and four Idaho County combinations used the earlier record and neighbor evidence. Multi-lot sets require positive shared edges and matching records. Single-lot checks confer no ownership clearance.

[15 native results](native.json) · [USGS grid identities](grids.json). The fewest lots came first, then greatest contained coarse return. All 15 had complete native 1 m coverage and zero identity differences. Five Valley layouts reached 132.2279052734375 m, 17.7720947265625 m short of 150 m. Six reached 106.03369140625 m. The four Idaho County returns were 77.875, 81.1766357421875, 85.1605224609375 and 87.0694580078125 m. The other 68 remain pending with exact coarse figures and reasons. The 814 prior pending entries are outside the newly eligible set. [Six additional parcel holds](holds.json) received fresh S2-P traversal. One missed upper terrain. Five cleared coarse terrain only and remain unresolved on original records and forest contact.

[Eight Bear Lake results](bear.json) used the [same verified grid](../se103/grids.json) after confirming that it contained each corrected layout and its measurement margin. Two returned 97.74267578125 m and six returned 96.2393798828125 m. All 23 native results failed terrain. None was within 5 m of the return requirement. Steepness remains a warning. Each result retains its routes, exposure, road gap and seven travel distances.

[Operating references](areas.json) include the named Idaho resorts, adjacent-state references, 49° North, Bluewood and Mt. Spokane. OpenSkiMap records Spout Springs as abandoned. Map and older affiliation checks cannot clear indirect interests or subdivisions. Title, swaps, deed restrictions, conservation terms, winter rights and sale status remain unresolved. No handoff or dossier qualifies.

## Earlier ledgers

- [#594 Idaho](../bitterroot80/report.json) and [#604 Blaine and Idaho County](../id83/report.json). Montana, Klamath and eastern Oregon are outside this replay.
- [#613 Washington](../floor86/compare.json), [#613 Idaho](../floor86/idaho.json), [#622 Bonner, Benewah and Washington](../gaps88/layouts.json). Earlier measurements and contact-only evidence are references only.
- [#636 S2-P](../private91/README.md) contains the King, Lewis, Pierce, Klickitat and Chelan source lots. [#622](../gaps88/wa.json) includes Snohomish. [#644](../recovery93/README.md) covers the Pierce and Kootenai follow-up. The Washington DNR denial was respected.
- [#651](../id95/README.md) covers Custer, Big Hole and the SE groups. [#655](../id98/README.md) retains the Lemhi and Cassia coverage gaps and Big Hole windows without additional layouts. The [60 King cases](../id98/wa.json) remain unverified. [#666](../king101/README.md) covers the other 293 King cases and the Boise front. King tax contacts remain contact-only. The recorder prohibits bulk queries. Owyhee produced no S3 layout. No Gem geometry was inferred.

## Washington forest corners

[171 windows](windows.json) touch the 1 km national forest margin. The station count ruled out 158, including all Colville windows and all Asotin windows. Four Garfield and nine Columbia windows remained. [Strip hashes](strips.json) use original lot boundaries from the Washington Current Parcels service. The 4,159 Garfield and 5,477 Columbia features included three missing Columbia geometries, so coverage is partial. PAD-US fee, SMA and tribal cuts used the same rule, including the statewide tribal layer covering the Spokane and Colville reservations. No parcel work was undertaken in station-count skips.

[73 edge features](corners.json) yielded four without a pixel center, 39 high cells beyond 5 m and [30 corners](blocks.json) at five stations and r² 0.6122076903424987. All were floor near misses. The statewide feed lacks a recorded-owner field. [Garfield County](garfield.json) supported in-memory comparisons for six roots. Of 14 connected choices, eight were floor near misses and six had a source above 5 m. The other 24 roots are ownership_unverified. No qualified block entered ranking or lidar.

## Replay

Use the project Python environment and shared caches. Set SNOW_NEIGHBOUR_WORK to a fresh absolute scratch directory. Set SE103_WORK to the scratch from [the corrected SE replay](../se103/README.md), including allgeo and the verified se103-4 grid. Copy the calibration inputs into the cal subdirectory of the new scratch directory. Use separate processes as below. The native, Bear Lake and Washington runs have separate meters. Combined transfers were 333,689,419 bytes. Minimum sampled free space was 25,307,684,864 bytes.

```sh
root="$SNOW_NEIGHBOUR_WORK"
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$SNOW_NEIGHBOUR_WORK/cal.log"
python scripts/snowrecon_rescreen106.py catalog fetch masks boundaries maps replay parcel_holds
python scripts/snowrecon_rescreen106.py run_native
mkdir "${root}bear" "${root}wa"
echo 0 > "${root}bear/bytes"
SNOW_NEIGHBOUR_WORK="${root}bear" python scripts/snowrecon_rescreen106.py se8
cp "$root/shapes" "${root}wa/shapes"
SNOW_NEIGHBOUR_WORK="${root}wa" python scripts/snowrecon_wa106.py triage acquire strips download corners garfield access
python scripts/snowrecon_rescreen106.py finish
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_rescreen106.py tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py --tb=short && node tests/se103_browser.cjs && node tests/rescreen106_browser.cjs && python scripts/check_snowrecon_story.py
```

S2 and S2-P with M1 reproduced the Sweet Grass trio at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remained excluded last.
