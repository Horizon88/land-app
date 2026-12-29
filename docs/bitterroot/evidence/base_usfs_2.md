# Bitterroot private bases and public returns

All 12 earlier candidates and two additional requested controls (13136604101030000 and 13146733101270000) are **not confirmed**. R0 remains unverified. Nothing here changes the private grade or authorizes access.

## What changed

Three cards still show at least 150 m from above the East floor when the earlier pixel test runs on the finer grid. That test allows a path to descend gently across a hillside whose local slope is 15–25°. The new route checks the actual grade of each step too. The longest qualifying sequence found across all 14 cards drops 115.566650390625 m. The two private road legs belong to overlapping variants of the same base. Both stop 6 m short of the public return.

## How to read the evidence

- Each 3 km buffer uses a USGS 1 m elevation product listed by The National Map. The ImageServer requests lock the terrain rasters by ID and resample bilinearly to 3 m in EPSG:32611. SHA-256 values cover the exported GeoTIFF windows. Each window lists the contributing source products and request parameters.
- Public terrain is Bitterroot National Forest fee land in PAD-US 4.0, excluding the parcel and every pixel touched by Selway-Bitterroot Wilderness plus a one-cell halo. Census TIGERweb returned zero tribal-area intersections for the search envelope. A nonzero count halts the build. Contact length uses the shared 10 m boundary tolerance and never expands the route mask.
- Dijkstra searches uphill from public cells beside the private base. For each reachable start it retains the shortest horizontal path to a contact. It prefers a descent of at least 150 m starting above East, then the most drop, then the shorter path. Both surface slope and step grade must be 15–25°. Diagonal moves cannot cut an excluded corner. These grid paths do not exhaust every possible trail alignment. The private return uses the shared 30 m fall-line test.
- Private road legs use a separate 25° grade limit and only roads intersecting the parcel. The road leg must stay inside the polygon and avoid federal fee and wilderness geometry. Transfer distance is the measured gap between legs. The search permits up to two grid steps to locate the first private grid centre. A gap over one step cannot support confirmation. An absent leg means no route was established by this search.
- R1 and R2 are shadow fits. East is the earlier diagnostic only. Capacity uses the shared private tracked model on East-supported 15–35° terrain that can descend to the selected contact. Zero reachable acres means the selected network cannot support modeled laps. The steep run is the longest continuous descent on terrain over 35° in the entire public buffer.
- A return below 150 m, a start below East or less than 150 m of East-supported vertical gives **not confirmed**. Otherwise a missing road connection, a sustained steep run or capacity below the shared target gives **weakened**. Only the remaining cases could be **confirmed** diagnostically. The 5 m discretion rule for private tiers is unchanged.
- Forest Service map and winter recreation pages returned HTTP 403, the GIS directory timed out and the public GIS search gave no corridor designation. Over-snow vehicle status stays unknown. Commercial guiding requires an outfitter-guide special-use permit. Winter road maintenance and legal access are unverified.

## Rebuild

Use an empty scratch directory and the earlier Bitterroot cache containing the pinned Montana PAD-US archive and Selway geometry. Supply the Census TIGER 2025 Ravalli roads ZIP separately. The builder enforces a 5 GiB free-space floor and 1.5 GiB scratch limit.

```sh
python scripts/snowrecon_bitterroot_base2.py "$scratch" acquire
python scripts/snowrecon_bitterroot_base2.py "$scratch" build "$cache" "$roads_zip"
python -m pytest tests/test_snowrecon_bitterroot_base2.py
node tests/bitterroot_base2_browser.cjs
```
