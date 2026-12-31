# Replaying Run 147

The registered method is in [snowrecon_r147_method.md](snowrecon_r147_method.md). This survey does not feed live rankings.

## Offline checks

Use the SnowRecon environment and a private scratch folder outside the checkout. Never publish scratch. Keep the Run 145 cache, the Run 147 cache in ~/.cache/snowrecon/r147, and the shared DEM and map sources. Check free space before starting. The native check also needs the local hash-matched archives, OSM snapshot and C++17 compiler.

```sh
df -h .
export PYTHONPATH=scripts
export SNOWRECON_SCRATCH=/tmp/sr147
export SNOWRECON_DEM_CACHE=/tmp/bst125/dem
python scripts/check_snowrecon_r147.py
python scripts/check_snowrecon_r147.py --native
python -m pytest tests/test_snowrecon_r147.py tests/test_snowrecon_sweetgrass.py
node tests/test_snowrecon_r147.cjs
```

## Full build

The live acquisition functions contact GSI only. For exact reproduction use the original cache snapshots. Obtain the B71 exclusion and census commit listed in the product before assembling the report. Run acquisition steps serially because each uses up to two requests.

```sh
python -c 'import snowrecon_r147 as s; s.prepare(); s.missing(); s.capped()'
python -c 'import snowrecon_r147 as s; s.claims(); s.expand(); s.initial(); s.surface_bounds(); s.new_queue(); s.extend_new(); s.confirm()'
python -c 'import snowrecon_r147_context as c; c.backup(); c.areas(); c.gaps(); c.claims_audit()'
python -c 'import snowrecon_r147_roads as rd; rd.osm(); rd.stations(True)'
python scripts/snowrecon_r147_report.py
```

If a source changes, stop and re-evaluate the affected evidence. After interruption, resume the new-shape queue with `s.resume()` from the same private scratch. The report refuses to publish a pass without a separate dossier. Never apply this snapshot's conclusions to changed inputs.

## Reading the ledger

- Coverage uses Run 146 sorted lot indices. Reconstruct the 191,595 groups using `missing()`. A key's count includes every group that needs it. Counts overlap. Pixel counts refer to missing pixel centres inside the parcel. Each pin stores the prior and refreshed digest and outcome. Identical bytes mean zero resolutions for that key.
- The capped dictionary uses Run 146 ledger indices. Blocks are cumulative best medians, one per 200 fitting pairs including the final partial block. The first value must equal the earlier measurement. Bases shared across pairs need one vote calculation.
- Graph indices address the ordered lot digest list. The reopened prefix precedes screened neighbours. Every connected selection with a new lot has a root in that prefix. The graph plus the C++ enumerator reproduce the ordered five-column, negative-padded set inventory without millions of duplicate rows. Use Run 145 census areas as the enumerator input. Row numbers start at zero after the area-sum filter. Apply exceptions before counting results.
- For every remaining row take the maximum upper endpoint minus the minimum lower endpoint across the group's native bounds. A null member means unresolved, never zero. Below 145 m, subtract the drop from 145 for the distance to discretion. The remaining rows are keyed by number in cases. The coarse bounds only order the queue. The original Stage 2 queue and the supplemental 51 new caps both use 200-pair blocks through pair 2,000. The latter are tracked separately in cases.
- Each review tuple gives the zero-based fitting pair, median, lower quartile, vote count and station index. Only strict return and snow passes incur road work. A road window is an inclusive z16 rectangle. Hashes of empty files correspond to absent tiles. The nearest public road uses the live GSI class filter. The OSM distance uses eligible road classes from the pinned Hokkaido snapshot. Neither establishes access rights.
- Backup cells reuse earlier results for the same groups and reference the new ledger for additions. Multiple lines may touch the same assembly. Line lengths are intersections, including zero-length touches. Endpoint drops refer to the original transect resampled on DEM1A. The missing count applies to the whole transect, including its endpoints. A transect is never a lot.
