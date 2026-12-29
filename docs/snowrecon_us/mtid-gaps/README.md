# Red Lodge, Adams and Elmore

Open `#snowrecon-mtid-gaps` in Plot Swipe. The live deck uses the existing 60 km SNOTEL fit and the private tracked model. It lists two passes at two distinct Adams County sites, two near misses on capacity and one rejected Elmore example. Road intersections do not establish winter access. Title, sale availability and access rights remain unverified.

## Reproducible live screen

The Red Lodge center at 45.04° N, 109.2° W qualifies. The two other grid centers lack a reliable fit. The additional 45.18° N reference checks the planner’s fit and does not create an overlapping search window. The Carbon and Stillwater mask returned 35 parcels. After public and tribal checks, one parcel remained and failed the initial relief test.

The Idaho D3 public parcel service provided layers 4 and 3 for Adams and Elmore. Only existing qualifying masks with eligible pixels in those counties were used. No open polygon source was found for Gem or Lewis. Lewis had no qualifying query pixels. Custer remains restricted. The statewide count is shown for gaps. The screen excludes prior parcel IDs, including the Idaho sweep, Payette, Wyoming backup, Beartooth and Clearwater.

The acquisition uses the Clearwater mask and query functions, USGS 3DEP 1/3 arc-second data, PAD-US 4.0 non-private fee exclusions and 2025 TIGER county and tribal boundaries. Mask pixels must reach 150 m above the center fit. A two-pixel edge allowance precedes exact polygon checks. Road proximity uses TIGER roads. The final fit is at the plot centroid. Assemblies can contain up to three parcels in the same group. Shortfalls up to 5 m require every other gate to pass. They remain discretionary and retain exact measurements.

## Separate diagnostic replay

Only `shadow.json` holds alternative results. It cannot feed live badges, pass counts or the viewer. The Bitterroot replay uses the original 117 outlines and recorded R2 evidence, recomputes ski area and vertical on the 10 m terrain grid, and preserves the measured return, road, steepness and transport inputs. Ward and Bear Creek include five singles and their published pair.

The grid replay lists all original unverified entries, including those outside the original footprint. Only in-footprint qualifying entries get masks. The southern Idaho grid retains the ten-county scope of its source. State totals count grid entries, so the Idaho grids can overlap. Parcel screening deduplicates within each state. A shared parcel connects passing assemblies into a single site. The nearest configured ridge vertex selects the R1 diagnostic only. The R2 fit combines SNOTEL and cooperative stations within 60 km. Candidate centroids are refitted, so some already have a usable R0 fit. The summary separates passes with no centroid R0. Missing 3DEP pixels along the international boundary are excluded and counted. Coverage gaps and skipped or ambiguous records are explicit in the cell audits.

## Build

Run `python scripts/snowrecon_mtid_gaps.py build` with the shared SnowRecon source cache. The build expects the Montana, Idaho and Wyoming PAD archives, TIGER county and tribal files and Bitterroot source tiles. It reads the Idaho and Wyoming grid products from the checkout or pinned Git objects for PRs 221 and 217. It streams missing terrain windows and retains packed masks. Storage guards require at least 5 GiB free and less than 2 GiB of working files. The preflight byte count is in fits.json. Use `python scripts/snowrecon_mtid_gaps.py check` to verify published data offline.
