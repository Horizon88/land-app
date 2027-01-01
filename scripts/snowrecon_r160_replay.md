# Run 160 replay

Run `python scripts/check_snowrecon_r160.py` for the offline check of the published census, stage outcomes, controls, tile budgets and privacy pins. Run `python -m pytest tests/test_snowrecon_r160.py` for rejection tests.

The following is the original survey sequence. Rebuilding requires the local pinned archive and tile collections, scientific Python environment and a fresh private SNOWRECON_SCRATCH directory. Keep paths and intermediate geometry out of version control. The native acquisition steps can access GSI if the cache is incomplete. Do not repeat acquisition for routine checks.

1. Place the local archive inventory in the scratch file `paths`, one path per line. Run snowrecon_r160_land.py, then snowrecon_r160.py. Only public-coordinate polygons from size- and hash-matched archives enter the survey.
2. Call snowrecon_r160.build(), then snowrecon_r160_roads.census(). The original census used the parent band and view for scheduling. After measurement, snowrecon_r160_roads.bands() replaces the band with the shape's own centroid band for reporting. The final order does not change membership. The recorded view for each diagnostic card is evaluated at its base.
3. In snowrecon_r160_native, run prepare() and complete_roads(). The first 21 road keys in the published manifest complete the last stage-one distance proof. Run snowrecon_r160_proof.first(). In snowrecon_r160_screen run screen(), allocate() and corridors(). Keep the original tile inventory fixed when comparing acquisition counts.
4. Run snowrecon_r160_fit.run(). In snowrecon_r160_report run controls(), cards(), coverage(), publish() and verify_cached(). The last check remeasures the fine lift gain and all original review distances. The first ten diagnostic cards replay from native samples.
5. Check the published product again. The 13 replay rows point to final lift outcomes in trials. Terrain holds remain unresolved. Corridor area sums the clipped portion of each tested lot once within its town and band. It excludes unmeasured land.

## Public-land correction

Keep the original search results as the baseline. The correction is additive. The review defines effective width as twice the intersection area divided by its perimeter in EPSG:32654. This is an area-based estimate. It does not measure maximum penetration. Retain the independent Run 149 maximum-depth evidence on existing extensions. Check each source separately and never cut a strip out of a lot.

After the baseline replay, call layers() and regroup() in snowrecon_r160_slivers. The archived inventories of the ten participating towns and the Run 149 and lane 5 extension geometries supply the footprints. Read the inherited stops, exclude the reserved scope, and intersect full geometries with the three pinned layers. Reconnect the restored lots to the existing eligible graph by shared edges and overlaps. Test the restored lots individually, their affected full blocks as terrain bounds, and all eligible single additions to original road-review sites through five lots. Full blocks above five lots cannot be reported as sites.

In snowrecon_r160_delta call roads(), refine(), native_scan() and finish() in that order. Keep a separate disk log for this supplement. The original frozen input hashes refer to the pre-correction products. The new stamp includes the corrected census, sidecar and scripts. Look up lot hashes in the correction ledger for source measures, contacts and corresponding block or extension keys. The ledger records missing road keys even where an independent relief ceiling rules out a return.
