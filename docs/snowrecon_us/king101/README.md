# Idaho returns, King County records and Oregon terrain · 1 January 2027

[Phone cards](index.html) · [Native measurements](native.json) · [USGS identity checks](grids.json) · [Meter and calibration](summary.json)

**No new lead. Coverage is partial.** Eight Valley layouts shared a 97.007080078125 m return and 418.23427708791974 m vertical. The best return on the two measured blocks missed 150 m by 52.992919921875 m. The two other layouts returned 79.7559814453125 and 82.3641357421875 m. Both routes cleared the sustained steepness check in all ten. None qualify for discretion. Each layout retains steep share, longest section, avalanche exposure, mapped road gap, local floor and travel distances.

## King County

The [recorder](https://recordsearch.kingcounty.gov/LandmarkWeb/) offers a public parcel search. Its terms prohibit high-volume automated index queries and data mining. Only the landing page was checked. The [network log and 293 outcomes](king.json) use 22 assessor detail pages in sorted parcel order. A parcel-matched Name cell supplies a contact signal only. No personal fields were saved. 253 combinations have contact evidence only. The other 40 include 112109HYDR, which lacks usable evidence. Those remain not_checked on the assessor host. No recorded matches or differences established, no new layouts. Lewis and Pierce remain pending_lidar_final.

## Idaho

| County | 0.1° windows | At least five stations |
|---|---:|---:|
| [Owyhee](Owyhee.json) | 268 | 48 |
| [Ada](Ada.json) | 48 | 0 |
| [Boise](Boise.json) | 79 | 67 |
| [Gem](Gem.json) | 29 | 9 |
| [Valley south](Valley.json) | 43 | 42 |

County counts overlap at borders. Valley includes cells intersecting the county south of 44.5° N, including the intersecting row. S4 triage precedes private traversal. Eligible cells select origins only. The [Owyhee](Owyhee/unions.json) and [Front](Front/unions.json) unions intersect parcel geometry with IDL private land and subtract PAD-US 4.0 fee, BLM SMA and tribal land. Gem returned zero statewide parcels and its alternate catalog entry was secured. No secured service was queried. Gem coverage remains unresolved. Cells lacking a mapped private intersection supply no origins.

[Owyhee](Owyhee/coverage.json) had 33 private windows, 119 starts and seven distinct endpoints. All seven missed S3. [Front](Front/coverage.json) had 50 private windows, 74,514 starts and 982 distinct endpoints. Of these, 521 missed S3 and 421 remained below the ranking cutoff after the first 40 qualified. All 83 core windows have full DEM coverage. The existing D8 relief prefilter retains possible bands on the original 10 m surface. Neither the provisional station fit nor the bottom elevation clips the route.

[40 shortlisted corridors](sites.json) include 36 recorded matches, two multi-owner comparisons and two unresolved ownership cases. [Neighbor evidence](Front/contacts.json) covers 190 keyed lots and 1,501 directed contacts. Matching nonpublic record tuples in memory and a positive shared edge support expansion through five lots. [USFS and BLM distances](edges.json) cover every origin and lot in metres. 56 lots came within 5 m of either source. [Earlier evidence](prior.json) is indexed by lot. No M1, Benewah or Shoshone dossier was advanced. No claims, scoring or tier code changed.

[2,707 layouts](Front/layouts.json) include 1,212 boundary reviews, 197 fragmented footprints, 483 partial corridors, 805 pending lidar and ten measured. Each public layer is checked independently on every lot. Width or depth above 5 m holds the lot. Smaller overlaps are removed. The ten-layout limit was reached on two blocks. Pending cards show the exact 10 m drop of the highest-ranked corridor fully contained in each footprint. These figures cannot establish a native result. Native priority favors one to three lots, then the largest complete coarse return. The ten were measured at their own floors on two USGS grids with no missing cells and no identity differences.

[OpenSkiMap](operating.json) includes Bogus Basin, Tamarack and Brundage. The footprint, operating-name and [ski/club category](id-source.json) checks did not establish an exclusion. Indirect affiliations, mailing links and subdivision status remain unresolved. Improvement and million-dollar flags appear with the lot evidence. Title control, deed or swap limits, easements, winter rights and sale status remain unresolved. No outreach or decision items.

## Eastern Oregon

[558 recovered windows](fill.json) cover 494 Grant and 64 Umatilla features from [the earlier inventory](../eor100/other.json). Reconciliation used county, lot and private remainder area within 0.01 m². 19 remainders contained no cell center, 325 high cells lay beyond 5 m and 214 were forest corners. Of these, 123 missed station count. The 91 remaining footprints yielded 64 near misses, six without a floor and 21 qualified fits. Only 6N38000000200 exceeded the 161.17188752764642 m coarse threshold. Its longest return was 230.16644146682722 m but the upper rise was 37.19970125343468 m and none of 139 paths cleared the upper gate. No native escalation.

## Replay

Use an empty absolute SNOW_NEIGHBOUR_WORK directory, shared US caches, the #625 Oregon unions and calibration inputs including grid.npz in the cal subdirectory. Run from the repository root.

```sh
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$SNOW_NEIGHBOUR_WORK/cal.log"
python scripts/snowrecon_king101.py king triage Owyhee Front operating layout native citations oregon_geometry fill cleanup report
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py
node tests/king101_browser.cjs
```

S2 0105f964 and S2-P a8a61903 with M1 reproduced the Sweet Grass trio at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club remained excluded last. Range logs include byte offsets and SHA-256 for [Owyhee](Owyhee-ranges.json), [Front](Front-ranges.json) and [Oregon](Oregon-ranges.json). Combined meter 963,129,867 bytes. Minimum sampled free space 26,591,219,712 bytes. Only lane scratch was removed.
