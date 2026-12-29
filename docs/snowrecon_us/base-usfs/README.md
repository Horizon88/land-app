# USFS base study

Open [Plot Swipe](../../index.html#snowrecon-base-usfs) for the four #259 Montana site groups. The Madison group is a control because it overlaps an earlier private pass. The other three are existing shadow sites. A site represents the union of overlapping assemblies for sensitivity analysis. It does not establish common ownership, availability or access. The cards have separate decision IDs and list the original IDs in `also_in`.

The new scan of #259’s 28 pending rows produced zero additional sites. Eight Wyoming rows lacked edge-connected eligible pixels. All remaining rows missed the intermediate return. Both Montana rows and the Washington row also exceeded the steep-run limit.

## What the boundaries support

All four sites have small gaps between the private parcel polygons and mapped USFS fee land. No exact crossing is established. The Gallatin and Madison gaps are under one metre, so the 3 m grid still has shared edges. Their returns and capacity are conditional on that raster connection. Granite has a 3.0815754475121255 m gap and no shared edge at 3 m. Its teal line ends on public ground within the contact band. The road trace starts separately on private ground. No link is drawn or counted across the gap. Granite’s public metrics count zero connected terrain, and its steep run covers private ground alone.

## Reading the routes

- The private outline comes from the original assemblies. Thin white lines are available source parcel boundaries, not a complete cadastral map. Teal shows the ski return and dashed yellow the approach to a Census TIGER 2025 road. Neither trace establishes a right of access, winter maintenance or vehicle suitability.
- The site uses the highest R0 floor of its member assemblies. The study window extends 3 km from the union. USGS 1 m elevation products are averaged onto a 3 m UTM grid. Later tiles in URL order fill or replace valid samples. Any slope gap inside the buffer triggers the 10 m backup for that whole site. The report records the product hashes. Map shading is the app’s usual Terrarium layer.
- Public terrain requires edge-connected USFS-managed fee land in PAD-US 4.0. Wilderness and TIGER AIANNH pixels, including partial touches and a one-cell halo, are excluded. Contact measures perimeter within 10 m of USFS fee. The private road mask subtracts all mapped non-private fee, wilderness and tribal land, then reserves a cell half-diagonal for routing. The final centerline snap and every segment must stay inside the private mask.
- Ski routing follows strictly descending eight-neighbor steps on cells with slopes of 15–25°. Diagonal jumps over blocked corners are prohibited. Each start takes the lowest-cost path to a road-connected private cell. Cost is horizontal length times one plus absolute deviation from 20° divided by 5°. The displayed start has the greatest descent among these paths above the floor. The mean grade along a route can be lower than the terrain slope. The road leg minimizes length weighted by one plus squared rise/run. Net drop is first minus last sampled elevation, including no extra drop for the subpixel road snap.
- Private and public returns measure the separate #259 downhill sensitivities, with the public return ending at a private edge. The longest steep run uses steepest descent above 35° across the combined mask. The earlier range covers individual #259 assemblies. The four-rider capacity model uses only above-floor public cells with a ski path to a private road connection. The vertical input is the elevation range of those cells. This conservative estimate excludes steeper feeder terrain and private acres.
- **Confirmed** requires a route, at least 150 m routed drop, 150 m reachable vertical, three days of reachable capacity and no sustained steep run. **Weakened** has a route but misses a criterion. **Not confirmed** means no usable connection. These labels describe terrain evidence only. All cards remain diagnostic `base-usfs`, with `passed: false`. No changes to R0, the 5 m discretion rule or any prior decisions. R2 is unused.

Commercial use needs a USFS outfitter-guide special-use permit. Over-snow vehicle designation remains unknown. The [evidence](index.json) records the coverage checks.

## Reproduction

Run `python scripts/snowrecon_base_usfs_shadow2.py build` with the #259 pinned Git history, cached PAD-US and TIGER inputs, and USGS access. The builder reuses #259’s pending scan, including the shared US gates. It downloads missing DEMs sequentially and retains native-resolution window crops only until each state completes. The companion plan records tile hashes and any missing downloads. The disk guard reserves 5 GiB and scratch is limited to 1.5 GB.
