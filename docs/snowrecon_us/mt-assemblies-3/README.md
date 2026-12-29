# Montana return extensions

Open `#snowrecon-mt-assemblies-3` in Plot Swipe. Each card represents one measured combination. Use Rejected examples to inspect failures. Winter access remains unknown.

## Reproduction

Run `python scripts/snowrecon_mt_assemblies3.py build` with the #211 Montana DNRC and screen caches, PAD-US 4.0 Montana fee, TIGER county, AIANNH and road data, and the shared R0 station observations. Run `python scripts/snowrecon_mt_assemblies3.py check` for offline validation. The build requires 5 GiB free and limits scratch to 2 GiB. Native USGS 3DEP 1/3 arcsecond tiles are preferred from cache. For missing files the builder requests only the intersecting compressed blocks from the same TNM GeoTIFF, one tile at a time. The ordered relief reject records must reproduce #247's digest before selection.

## Selection

The 4,485 relief rejects include 1,980 singles and 2,505 combinations. Only singles may seed this pool. At 10 m, 95 singles contacted USFS fee. Prior assembly membership excluded 28 and missing R0 fits excluded 19. The other pool contains #240 and #247 Montana assemblies failing only the intermediate return gate. The report gives counts for each pool, the binding gates and the best outcome per earlier assembly.

Starting from the seed, evaluate each eligible addition within the 2 km inventory envelope. Each new parcel must share at least 20 m with a member. All must be private and in the same Montana county. PAD-US non-private overlap and TIGER AIANNH intersections exclude parcels. The maximum is eight parcels.

At each step, keep the largest increase in continuous 15–25° vertical for which the best fall-line path crosses the parcel boundary and ends or starts in the addition. Prefer the finish closer to a mapped road on ties. Stop if no single addition extends the route. This greedy search can miss alternatives requiring a shorter first step. The card's extension trace records chord coordinates, direction and measured vertical before and after. The original R0 fit location is retained. The aligned 10 m grid is recomputed for each inventory window, so baseline vertical can differ slightly from earlier runs.

The shared gates are unchanged. A single eligible shortfall up to 5 m is discretion. Prior identical groups and supersets of prior passes are excluded. The report counts a connected group of passes as an extension when any member shares a parcel with a prior pass. Other passing groups count as new sites.

## Contact

Measure the parcel perimeter inside the buffered public fee union. The 10 m allowance accounts for cadastral registration differences. The sensitivity table also shows 0, 5 and 20 m. This estimate cannot establish a surveyed boundary or access right. A 75% public perimeter share flags an inholding. Totals sum assembly rows with overlapping parcels. The offline example clips the USFS fee near a real #240 passing assembly.

Bitterroot remains outside this run under #235. Nevada was closed out separately under #241.
