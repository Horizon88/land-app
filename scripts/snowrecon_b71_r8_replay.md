# Former ski hills · lane 8 replay

Run `python3 scripts/check_snowrecon_b71_r8.py` for the offline checks.
The ledger contains the native trial measurements, each connected set
and its limiting bound. The Yuzawa audit columns are zero-based lot
indices into the sets file, first stop, inset span and relief ceiling.
The other audits use the corresponding hill's lot index, first stop and
that bound. A span is an upper limit on lift length. A relief ceiling
includes an 18 m halo, so it may overstate the available drop.

The three terrain results and Yuzawa are survey evidence only. Where
a layer is missing, no permission, title or winter access is inferred.
The window builder uses the mapped road tiles available in the frozen
cache. The missing tile count covers the containing coarse tile rectangle.
Small catchments remain unresolved. The coarse data never gates a route.

## Field reproduction

Use the same local SnowRecon caches, private archive path index from lane 7,
Chubu OSM extract and source commits pinned in the scope and ledger. Set
SNOWRECON_SCRATCH to a new private directory outside the checkout. The
public acquisition stages need disk and network access. Use one stage at
a time. Retain all shared tiles. Check the source pins before accepting
any new measurements. Run from the repository root.

```sh
set -e
export PYTHONPATH="scripts:${PYTHONPATH}"
python3 scripts/snowrecon_b71_r7_controls.py
python3 scripts/snowrecon_b71_r8_sets.py
python3 -c 'from snowrecon_b71_r8_scope import acquire_coarse; acquire_coarse()'
python3 scripts/snowrecon_b71_r8_lines.py
python3 scripts/snowrecon_b71_r8_hills.py
python3 -c 'from snowrecon_b71_r8_hills import *; import snowrecon_b71_r7_snow as sn; sn.seeds=lambda: windows()+[x for x in seeds() if x["id"]==Y]; sn.build_snow()'
python3 scripts/snowrecon_b71_r8_native.py
python3 -c 'from snowrecon_b71_r8_native import *; control(); bounds8(); subset_result(); fetch_hills(); runs()'
python3 -c 'from snowrecon_b71_r8_report import *; roads8(); repeat()'
python3 -c 'from snowrecon_b71_r8_lots import *; extract8(); structures8(); screen(); test_sets()'
python3 scripts/snowrecon_b71_r8_prior.py
python3 scripts/snowrecon_b71_r8_report.py
```

Compare the intermediate sets, hill windows and lot census with the
committed products before each terrain step. Do not switch archive
editions or substitute a different source on a failed pin. Regenerating
the window census against a changed road cache can change drainage stops.
The prior-shape comparison uses published SHA-256 shape keys. Lane 7's
parcel census supplies the Yuzawa inputs and its reference return is
replayed separately.
