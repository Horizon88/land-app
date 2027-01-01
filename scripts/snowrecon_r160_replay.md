# Run 160 replay

Run `python scripts/check_snowrecon_r160.py` for the offline check of the published census, stage outcomes, controls, tile budgets and privacy pins. Run `python -m pytest tests/test_snowrecon_r160.py` for rejection tests.

The following is the original survey sequence. Rebuilding requires the local pinned archive and tile collections, scientific Python environment and a fresh private SNOWRECON_SCRATCH directory. Keep paths and intermediate geometry out of version control. The native acquisition steps can access GSI if the cache is incomplete. Do not repeat acquisition for routine checks.

1. Place the local archive inventory in the scratch file `paths`, one path per line. Run snowrecon_r160_land.py, then snowrecon_r160.py. Only public-coordinate polygons from size- and hash-matched archives enter the survey.
2. Call snowrecon_r160.build(), then snowrecon_r160_roads.census(). The original census used the parent band and view for scheduling. After measurement, snowrecon_r160_roads.bands() replaces the band with the shape's own centroid band for reporting. The final order does not change membership. The recorded view for each diagnostic card is evaluated at its base.
3. In snowrecon_r160_native, run prepare() and complete_roads(). The first 21 road keys in the published manifest complete the last stage-one distance proof. Run snowrecon_r160_proof.first(). In snowrecon_r160_screen run screen(), allocate() and corridors(). Keep the original tile inventory fixed when comparing acquisition counts.
4. Run snowrecon_r160_fit.run(). In snowrecon_r160_report run controls(), cards(), coverage(), publish() and verify_cached(). The last check remeasures the fine lift gain and all original review distances. The first ten diagnostic cards replay from native samples.
5. Check the published product again. The 13 replay rows point to final lift outcomes in trials. Terrain holds remain unresolved. Corridor area sums the clipped portion of each tested lot once within its town and band. It excludes unmeasured land.
