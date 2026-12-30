# Central and southern Idaho and Nevada lidar audit

The 136 pending layouts in #325 resolve to ten connected sites. A site joins layouts transitively by shared lot in the same county. The site key is the union of those IDs. Its representative is a compact layout, never the whole union. New sites take priority, followed by lot count, longest return and stable ID. All of these layouts are variants. The new Shoshone candidate belongs to the northern lane.

| Area | Layouts | Sites | Site evidence |
| --- | ---: | ---: | --- |
| Adams | 8 | 2 | Two prior failed references |
| Valley | 112 | 5 | Three prior failed references and two newly measured failures |
| Carson City | 2 | 1 | Incomplete COG coverage |
| Elko | 6 | 1 | Previously confirmed |
| Washoe | 8 | 1 | Incomplete COG coverage |

The class belongs to the measured reference. **130 layouts inherit evidence** because their lots or floor differ. These layouts remain pending with a reason and a separate reference class. Only the measured Elko pair gets a positive lidar result. The five other Elko layouts do not have independent measurements. Five Idaho references and the Elko pair reuse #304 or #315. The audit copies the original metrics, including their limitations. Older checks without private road evidence leave that route unknown. A previously measured reference must fit wholly inside the site's lot set. Partial overlaps with larger historical assemblies are recorded in related claims. No plot changes tier. Only matching geometry and floor get a mapped route.

The two fresh Valley returns measure 93.5030517578125 m and 91.4229736328125 m. Both reach a road cell. The return gate rules out both. Elko's existing pair has no verified private road connection. See its linked diligence file. No new site qualified for handoff.

Carson City and Washoe use the corresponding #173 seed's Sierra calibration. Elko uses the published R0 floor for the Ruby Mountains pair near 40.69° N, south of #288's cells 331, 346 and 347 at 41.4° N or farther north. Both Sierra queries returned TNM products. Usable COGs left gaps inside the required private terrain and gradient buffer. Both stay pending retry. No gaps were filled.

## Replay

From a checkout with #327 in git history, run `python scripts/snowrecon_lidar_id_south_nv.py <empty-scratch-directory>` with the existing SnowRecon TIGER cache. The only cadastral attribute requested is parcel ID. The builder checks geometry centroids, removes disputed strips, then uses #315's route evaluator on the standard 3 m working grid resampled from 1 m products. No snow observations are fetched. The report records source commits, windows, grid digests, regression proof, metered bytes and disk low-water mark. The plan lists retries and budget deferrals.

Run `python -m pytest tests/test_snowrecon_lidar_id_south_nv.py` and `node tests/lidar_id_south_nv_browser.cjs` for offline checks. The browser test opens all ten representatives in Plot Swipe and checks decisions and pin persistence at two widths.
