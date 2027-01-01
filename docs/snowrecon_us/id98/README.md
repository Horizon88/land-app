# Big Hole, Lemhi, Cassia and King County · 1 January 2027

[Phone cards](index.html) · [Inputs](sources.json) · [Controls and disk log](summary.json)

**No new lead.** Four Idaho windows reached the private corridor search and yielded zero qualifying endpoints. Washington returned boundaries without recorded ownership. No new 1 m layout, Montana handoff, discretion case, tier change or claim resulted. Unverified records and terrain-only traces remain outside the candidate list.

## Big Hole

The [52 missing windows](windows.json) come from [#651](../id95/Big-Hole/coverage.json). All had empty tile lists under the previous download allocation. The [current TNM catalog](terrain.json) lists both required 1/3 arc-second products. Window intersections with TIGER county boundaries give 39 in Clark alone, 11 in Bonneville, one in Fremont and one crossing Clark and Fremont. The group label covers a wider area than the named range.

Station counts at the window centers came first. Forty-eight windows had fewer than five stations and were skipped. All four remaining windows fall in Clark. The new n45w113 tile covered every core cell. The [Clark extract](Big-Hole/unions.json) had all 3,728 features. The hash covers its local union in the search envelope, including neighboring tiles for the halo. S2-P used the recorded parcel footprint intersected with IDL private land, removing PAD-US fee, BLM SMA public and tribal land. No station mask or return-bottom floor test clips the traversal.

| Window | Stations | Center r² | Valid core cells | Endpoints |
|---|---:|---:|---:|---:|
| -1124_445 | 6 | 0.28836623139222095 | 1,199,448 | 0 |
| -1123_444 | 5 | 0.12268542968409983 | 1,200,682 | 0 |
| -1123_445 | 6 | 0.28836623139222095 | 1,198,476 | 0 |
| -1122_444 | 5 | 0.10710440128198612 | 1,199,448 | 0 |

[Window evidence](Big-Hole/coverage.json) includes polygon hashes. S3 had no paths to evaluate. Center fits are for scheduling only. Any future layout needs its own clipped-footprint floor, per-lot public overlaps within 5 m and verified native terrain.

## Ownership gaps

* [Lemhi manual list](manual.json) preserves each prior trace's rank, travel distances and exact length outside the rechecked 192-feature subset. Ranks 6, 9, 15 and 22 have no intersection. Ten intersect at least one polygon. The subset offers no verified parcel key or recorded ownership. All 14 remain terrain evidence only.
* [Cassia](cassia.json) has 97 county-intersecting windows. Each has at most four stations, so none entered S2-P. The earlier HTTP 403 service received zero requests.
* The statewide parcel layer returned zero records for both counties. The alternate county collection has neither county. The public catalog returned the previously restricted services. IDL distinguishes management classes without establishing common ownership. Those gaps remain open.

## Washington

The [353 deferred entries](../retry90/deferred.json) had no numeric ranks. We kept their existing parcel-key order. [The first 60](wa.json) share 18 distinct King County lots and 136 directed neighbor contacts within 5 m. [293 remain](deferred.json). Exact contact lengths, gaps and overlaps remain visible. County tax contacts cannot establish common ownership. No ownership group was formed.

[Neighbor checks](neighbours.json) cover 63 distinct keys. Fifteen of the 18 original lots reached $1 million in combined appraised land and improvements. No original lot showed positive improved value. Physical development and subdivision status remain unverified. [Lewis and Pierce](tnm.json) retain pending_lidar after the dated TNM comparison found no new product.

[OpenSkiMap](operating.json) shows operating polygons at Grand Targhee, Kelly Canyon, Pomerelle and Magic Mountain. The [Wyoming comparison](maps.json) found 10 parcels intersecting Grand Targhee and eight with a matching resort label in the recorded fields, consistent with [#591](../west79/run.json). That label alone does not establish control. Comparisons ran in memory. Washington boundary and run checks provide no clearance. Operating affiliations, corporate ties, deed and swap restrictions, easements, winter access and sale status remain unknown. Travel distances are in km.

Alaska — closed: no 1 m (Kenai 0 hits) + AWDB location-blocked (US runner / Actions billing). No Alaska run.

## Replay

Use a fresh SNOW_NEIGHBOUR_WORK directory and existing SnowRecon caches. Copy the calibration inputs to its cal subdirectory. Run from the repository root.

```sh
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$SNOW_NEIGHBOUR_WORK/cal.log"
python scripts/snowrecon_id98.py
python -m pytest -q tests/test_id98.py tests/test_search_gate2.py data/s2p90/test_private.py data/gate76d/test_module.py
node tests/id98_browser.cjs
```

S2 0105f964 and S2-P a8a61903 remain pinned. CAL-SG-YC with M1 reproduced the Sweet Grass trio in both modes with floor 2236.420707153126 m, return 482.558837890625 m and vertical 804.4054647218741 m, steep review. Yellowstone Club stayed excluded and last. The run metered 412,006,154 bytes. Minimum sampled free space was 8,242,343,936 bytes. Only disposable scratch may be removed.
