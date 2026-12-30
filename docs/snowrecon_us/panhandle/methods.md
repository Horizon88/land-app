# Northwest Montana and Idaho Panhandle

Open [Western parcels](../../index.html#snowrecon-west-us) and look for the NW badge. White lines mark each parcel within the cyan footprint. The yellow-to-red-to-purple steepness layer uses Terrarium tiles for display. Numerical terrain results use USGS 3DEP.

## What a pass means

A pass is a terrain screen. It does not establish private title, former timber or mining use, availability, an easement, winter road maintenance, avalanche safety, or permission for operations on neighboring land. In particular, a zero road distance means that a TIGER road intersects the cadastral polygon. An edge within 50 m of a USFS or BLM fee polygon is a potential connection only.

The four-rider scenario uses six laps per day, 8 m tracks, 22° nominal descent and half the above-floor 15–35° area. Three days without new snow is the minimum, with five days preferred. The 12-rider gross estimate on each card is separate. Storm intervals come from the closest qualifying SNOTEL station to each window centre within 60 km. They average gaps between separate snow-depth increases of at least 10 cm during December–March winters with 110 observed days or more. Consecutive increases form one event. Missing observations break the sequence. A pass can still have a longer storm interval than the modeled capacity.

## Selection

1. The 23 windows in `scripts/snowrecon_panhandle.py` sample specific ranges in seven counties. Fit the shared McCall calibration to NOAA GHCN records matched to SNOTEL within 60 km. A fit needs at least six stations, positive slope and R² of at least 0.4. Use the window centre for initial screening and the projected candidate centroid for the final gates.
2. Resample USGS 1/3 arc-second 3DEP tiles to a 20 m UTM grid. Connect cells at least as high as the window floor minus one standard error. Keep components offering 150 m or more above the floor. Query the mask envelope, then require that the parcel contains a retained cell centre. When a fit is unavailable keep terrain for evaluation. An unresolved final fit leaves above-floor vertical and capacity unknown.
3. Request only geometry and the parcel identifier. Sources are Montana DNRC cadastre, Boundary County public land records, Bonner County public cadastre, Kootenai ParcelsFull_KC and Shoshone County Parcels. Compare counts to the service and retry discrepant pages by object ID. The minimum is 20 acres per parcel, or five acres in Shoshone County to include smaller claims. Montana uses vacant and improved property classes. Bonner and Kootenai also require positive assessed or net value. Boundary and Shoshone use area and mapped public-land exclusion alone, a weaker private-land proxy.
4. Reject ambiguous identifiers, invalid geometries, inadequate DEM margins, centroids outside the window, prior Western screen overlaps and parcels with over 1% mapped PAD-US fee overlap. Count remaining parcels as screened. Consider contiguous pairs and triples joined by at least 20 m of common boundary. Cap assemblies at 200 ha. Individual large sections remain eligible.
5. Test at least 150 m of gross and above-floor vertical, positive above-floor ski area, a road within 1 km, no sustained slope over 35°, a continuous 15–25° return with at least 150 m of descent, a feasible cat route and three days of terrain. Return and transport routes use the full footprint, so verify whether the routes stay in the snow band. T-bar and tracked routes are supplemental feasibility tests. Gross relief and return are truncated to whole metres. Above-floor vertical uses unrounded elevations.
6. Exclude hard failures even when the snow fit is missing. Capacity from 2.25 to under three days can be a near miss. Rank by tier, preference for at least 250 m gross relief, USFS or BLM adjacency, then the calibrated Western score. The score gives road proximity the largest weight. Choose non-overlapping plots without reusing parcel IDs.

## Reproduction

Run `python scripts/snowrecon_panhandle.py` with repository dependencies. The builder reuses local window layers in `.west/panhandle` and elevation tiles in `~/.cache/snowrecon/us/dem`. Public services may change between downloads. It uses the shared US gates when available and the matching subset from a8338d6c otherwise. [The published index](index.json) records source hashes, tile digests, queried service counts, eligible parcel counts, relief options before assembly-area and road screening, candidates reaching capacity assessment and any overlaps with the original Western deck.

Run `python scripts/snowrecon_panhandle.py --check` offline for the field allowlist, thresholds, input hashes, assembly outlines, ID uniqueness, overlap, area and centroid checks.

## Five-metre discretion

A single relief or return miss of at most 5 m qualifies for discretion only with a verified passing snow floor, passing capacity and all other gates met. Unknown floor and capacity keep the plot unverified and below the near tier. The card still shows the measured value and shortfall. A verified floor failure, another failed gate or a larger miss excludes the plot. Gross relief and return use the original whole-metre measurements.

The input manifest pins the frozen gate module and configuration. Validation compares every frozen setting with the installed shared gates. Only the discretion margin may be absent in the shared configuration, in which case the frozen margin applies.

## Neighbour outlines

White lines show the selected parcels and nearby boundaries from the same filtered cadastral pages. If the filtered pages supply no nearby edges, the builder requests a local page from the same service without the acreage or property-class filters. Only the parcel key is requested for exclusion, and the cache stores geometry alone. Coverage is partial, especially at study edges and where smaller lots were outside the query. Only real boundary segments within 2 km of each footprint are included. The builder excludes the selected parcels, removes segments within 25 cm of the footprint and drops fragments shorter than one metre. Each separate GeoJSON contains line coordinates only. The map loads one file per plot and discards late responses after a swipe.
