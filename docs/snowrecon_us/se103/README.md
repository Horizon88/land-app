# South and east Idaho forest edges · 1 January 2027

[Phone cards](index.html) · [Layout evidence](layouts.json) · [Run log](summary.json)

## Scope and gaps

[Prior checks](closure.json) carry forward King’s 253 tax contacts and 40 incomplete cases. Recorder terms prohibit bulk queries. Owyhee had no S3 survivors. The two measured Boise / West Mountains blocks reached 97.007080078125 m, short by 52.992919921875 m, with 805 layouts awaiting lidar. All 558 eastern Oregon windows were filled without a qualifying combination. Lewis and Pierce remain pending_lidar_final.

[Gem](gem.json) remains no_open_parcel_geometry. The statewide query returned zero features, IDL lacks individual boundaries and the public catalog listed a secured layer only. The county page returned 403. No secured access or retry. The dependent checks and indirect affiliations remain unresolved.

The [inventory](sources.json) covers Caribou-Targhee, southern Sawtooth, Curlew and the Salmon-Challis south overlap. Clark, Custer and Butte were inventoried before reconciliation with the v21.02 northern scope and removed before ranking. Replay skips those downloads. Bingham has 18 null geometries. [Cassia](../id98/cassia.json) carries 97 windows below five stations as floor_triage. See [Big Hole](../id98/README.md), [Custer and Lemhi](../id95/README.md) and [prior queues](closure.json). Coverage is partial.

## Selection

Eleven complete counties supplied 263,868 features. [Strip hashes](strips.json) cover 26,473 within 1 km. Source feature numbers identify rows within counties. Full lots retain their boundaries through the IDL private intersection and public and tribal cuts. [Per-lot overlaps](overlaps.json) above 5 m require review. Of 3,963 private edges, 348 lacked a cell center and 1,528 had their highest cell beyond 5 m. Of the remaining 2,087 [corners](peaks.json), 759 lacked five stations.

[Contact evidence](neighbors.json) uses within-county checks up to 5 m. Only positive shared edges with matching comparable records connect lots. Owner strings stay in memory. The [rank table](blocks.json) orders qualified corners by height above provisional floor times private area in the largest connected one-to-three-lot option. Sixteen distinct blocks advanced and 113 records remain open. Layouts use their own floor. Coarse S2-P returns below 161.17188752764642 m remain visible. The largest coarse return of 276.1849151976837 m has a 6.962694218787649 m public overlap and remains under review.

[Operating checks](operating.json) include Grand Targhee and Beaver Mountain. Pebble Creek is a point only. OpenSkiMap and record checks cannot clear indirect ties, subdivision or mailing links. Improvement and high-value fields were unavailable. Deed and swap restrictions, easements, winter rights and sale status remain unresolved. Travel distances and mapped road gaps are screening evidence only. No lead or dossier.

## Overlap correction

[All 82 before and after](comparison.json) use the same county export for every lot in a layout. The #668 function at cba2544ee measures each source against the original lot. Depth and width up to and including 5 m stay in the footprint. Larger cuts are survey-only. The strip inventory uses the equivalent 5 m inward depth and 2.5 m radius tests. Reranking added 36 edge features and exchanged ranks 11 and 12. All 82 lot sets survived. 72 areas and 20 coarse returns changed, with no floor changes.

Caribou-6114 (formerly block 12, now 11) retains the entire 1,869,586.538049986 m² including the 2.3496585190451666 m SMA strip. The source already has two parts with zero shared edge, 1.998250048385671 and 1,869,584.5397999375 m². Its 118.17089957158896 m coarse return is unchanged. Both other fragmented layouts have zero public overlap. No permitted overlap causes a hold.

## Bear Lake block 4

Of 82 layouts, 46 need boundary review, three were fragmented, 14 fell below the coarse threshold and one lacked upper terrain. Only block 4 advanced. Eight layouts await lidar under the ten-layout limit. All ten measured layouts had complete native 1 m coverage with zero identity differences. Three tied at 97.74267578125 m return, 52.25732421875 m short of 150 m. Seven returned 96.2393798828125 m. All ten had 137.8677769483179 m vertical.

Metered transfers totaled 586,566,425 bytes. The minimum free-space sample was 20,827,992,064 bytes. Stage cleanup removed 799,633,408 bytes of lane scratch.

## Replay

Use shared US caches including Idaho PAD-US 4.0 and a new absolute SNOW_NEIGHBOUR_WORK directory with basename starting usaC103. Stage the calibration cache including grid.npz in its cal subdirectory. Cleanup removes the staged copy. Run from repository root.

```sh
PYTHONPATH=scripts:data/gate76d:data/s2p90 python -c 'import os, calibrate90 as c; c.cal.W=c.Path(os.environ["SNOW_NEIGHBOUR_WORK"])/"cal"; c.cal.DOC=c.cal.W; c.run()' > "$SNOW_NEIGHBOUR_WORK/cal.log"
python scripts/snowrecon_se103.py sources gem acquire land strips headers choose download extra
python scripts/snowrecon_se103.py operating peaks groups ranking bounds
python scripts/snowrecon_se103.py layouts scope
python scripts/snowrecon_se103.py native cleanup report comparison
env -u PYTHONPATH -u SNOW_NEIGHBOUR_WORK python -m pytest -q tests/test_se103.py tests/test_edge102.py::test_permitted_slivers tests/test_corners97.py::test_sweet_grass_corner tests/test_corners97.py::test_frozen_inputs tests/test_king101.py tests/test_eor100.py tests/test_id98.py tests/test_id95.py tests/test_ranges79.py tests/test_coverage88.py tests/test_private90.py tests/test_union90.py tests/test_warners96.py tests/test_search_gate2.py tests/test_regate74.py tests/test_blocks_ut_nv_id.py::test_replay_claims_and_budget tests/test_us72.py data/s2p90/test_private.py data/gate76d/test_module.py --tb=short && node tests/se103_browser.cjs
```

Both S2 and S2-P with M1 reproduced Sweet Grass at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club was excluded last.
