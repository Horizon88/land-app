# Replaying the northern survey

The frozen scope records the original parent and the restacked parent. The census was published at `c989cd9894e58676f20dbd040020d8816625a132` before the first northern native fit. Its final freshness stamp is metadata only. Compare parsed JSON after removing the top-level `_inputs` key.

Run `python scripts/check_snowrecon_r153.py` for offline checks without parcel archives. The focused tests are in `tests/test_snowrecon_r153.py` and `tests/test_snowrecon_r153.cjs`.

A full replay requires the pinned lane 4 and lane 6 Git objects, Run 152 caches, the original verified MOJ ZIPs and lot extracts, pinned N03, forest, planning, OpenSkiMap, Geofabrik and access inputs, and the Honshu and Hokkaido terrain caches. Use the same survey environment with a fresh private scratch directory. Stage the pinned Geofabrik extract as `tohoku.osm.pbf` and the pinned layer archives there. The belt loader reconstructs the preliminary cell table from the frozen census and verifies its hash. Never substitute a newer map or fetch missing cadastral evidence.

```sh
export PYTHONPATH=scripts SNOWRECON_SCRATCH=/tmp/sr153
python -c 'from snowrecon_r153 import controls, first, survey; controls(); first(); survey()'
python -c 'from snowrecon_r153_native import supplement; supplement()'
python -c 'from snowrecon_honshu_reopen import replay; replay("tsukioka")'
python scripts/snowrecon_r153_belt.py
python -c 'from snowrecon_r153_land import osm; osm()'
python scripts/snowrecon_r153_land.py
python scripts/snowrecon_r153_census.py
python -c 'from snowrecon_r153_native import north; north()'
python scripts/snowrecon_r153_report.py
```

Keep the original cache partition for the new-key ledger. The online road acquisition was used only on the initial build. First search each reference within a 650 m tile window, then extend to 6 km in card and frontier order. Four references retain lower bounds when the 300-key allowance runs out. Two northern relief-only rows use an interior point because no station exists. The two-region Hokkaido snow model is inherited from lane 4. Region is a model selection, not a municipal classification. Unknown road rights, title, plowing, club interests, assessed value and runout remain unverified. No dossier or private lookup plan was triggered.
