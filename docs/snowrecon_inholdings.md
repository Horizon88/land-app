# Western parcel pilot

Open Plot Swipe at `#snowrecon-west-us`. It shows likely private parcels with at least 150 m of sampled relief, including failures. The score orders leads for review. A card does not establish private title, availability, winter access, legal ski-through or permit eligibility.

## Scope and sources

Run `python scripts/snowrecon_inholdings.py` from the repository root with requirements installed. The builder specifies the query rectangles and service URLs. Remove the local `.west` cache before changing queries or refreshing GIS layers. Snow observations use the existing SnowRecon snowline cache. Services are live and may change. Run `python scripts/check_snowrecon_privacy.py` before publishing.

* Butte, Silver Bow County, MT uses Montana DNRC cadastral vacant and improved property classes and county prefix 01.
* McCall, Valley County, ID uses Idaho public parcel polygons with positive assessed land value and no standardized public agency.
* Afton, Lincoln County, WY uses the county download service's agricultural, residential and vacant residential classes.
* Only parcel identifiers and geometry are requested from these services. The builder discards conflicting geometries for a single ID, collapses duplicate shapes and requires a centroid in the study box, a covered DEM window and at least 80 projected acres. Montana and Idaho also prefilter by source acreage. Area and centroid use local UTM. This is a bounded pilot, not a statewide census.
* PAD-US 4.1 fee managers supply a second screen. Reject overlap above 1% of parcel area with any single fee feature. Flag fee land and USFS separately within 50 m, allowing for boundary alignment differences. Proximity alone cannot establish a shared edge or an inholding surrounded on all sides. No wilderness or roadless authorization is inferred.
* Road distance is the shortest parcel-to-centerline distance to Census TIGER primary, secondary or local roads, rounded up in meters. Zero means intersection. Roads and PAD-US were queried with a 3.2 km buffer and about 2 m line simplification.

## Terrain and weather

USGS 3DEP elevations sampled on an approximately 20 m UTM grid drive the score. Plot Swipe's independent Steepness layer uses Terrarium and can differ. The vertical is sampled relief. The shared fall-line algorithm tests continuous 30 m chords at 15–25° inside the polygon. The sustained steep flag requires 100 m of contiguous D8 descent on slopes above 35°. Cat and tracked side-by-side estimates connect the parcel minimum to maximum on an eight-neighbor grid at 25° and 15° maximum grades. These coarse routes omit road connections, vegetation and construction constraints. The T-bar flag requires 150 m of relief and a straight contained uphill chord sampled at grades of 0–25°. The view bonus counts clear 1 km downhill sightlines with at least 100 m of drop from 2 m above the summit, in 16 directions, ignoring trees.

NOAA GHCN-Daily archives SNOTEL snow depth. Station IDs are on each card. Use Basin Creek, Bear Basin and Cottonwood Creek respectively. For December–March winters ending in 2017–2026, require 115 valid days per winter. A storm starts on a daily gain of at least 10 cm. Collapse consecutive qualifying days and average intervals between starts within uninterrupted observations in each winter. Snow-depth gains are a refill proxy. The floor uses the existing 1,700 m Idaho anchor. Montana and Wyoming use the respective station elevation rounded up as a conservative screening assumption, not a fitted local snowline.

Capacity divides half the 15–35° plan area by daily track area for 12 riders × 6 laps × 8 m width × horizontal run implied by the relief at 20°. It assumes independent tracks and ignores connectivity. Three days is required and five is a stretch target. Refill comparison is separate.

## Ranking and gates

Pass requires the floor, relief and continuous intermediate return each at least 150 m vertical, road within 1 km, a cat route, no sustained steep run and three days of capacity. The floor applies to base elevation. Scores are independent of pass status. Each term caps at its stated weight.

| Term | Points |
| --- | ---: |
| Road proximity decreasing linearly to zero at 1.5 km | 30 |
| Base at or above floor | 15 |
| Return up to 150 m | 15 |
| Relief up to 300 m | 8 |
| Capacity up to five days | 10 |
| Capacity relative to mean storm interval | 5 |
| Cat round-trip efficiency up to 200 vertical m/km | 8 |
| T-bar or tracked option | 4 |
| USFS within 50 m | 3 |
| Open downhill sightlines | 2 |
| Sustained steep run | −20 |
