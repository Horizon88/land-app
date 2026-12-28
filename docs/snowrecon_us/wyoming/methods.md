# Wyoming terrain review

[Open the map](index.html) · [Idaho backup](index.html#W3-ID-RP07N05E130050-RP07N05E240050)

## What the maps show

The 10 Wyoming windows returned 720 cadastral records after the elevation-envelope query. Of 73 parcels meeting the initial checks, 32 single-parcel or assembly options reached the relief screen. Twelve stopped at the snow-floor check. Twenty in Crazy Woman and Centennial had weak snow fits and failed the measured return requirement. The atlas shows the first failed gate for each alternative. Assemblies can overlap. None qualified for Plot Swipe.

The five Idaho backup windows returned 825 records. Of 16 eligible parcels, 46 alternatives reached the relief screen and 26 reached full terrain evaluation. Three non-overlapping assemblies survived in Idaho City. The statewide service had no populated public ownership, assessment-category or land valuation fields for Boise or Camas County. All three remain unverified. Two also lack a qualifying parcel-level snow fit.

These counts describe bounded searches. They do not establish that all land in a county has been screened.

## Sources and limits

- The shared US gate module fits the NOAA GHCN and SNOTEL snow line within 60 km. An unqualified window stays unverified. A qualified window gets a second fit at each option centroid. The table lists window fits. Individual maps show the fit used for the option.
- A 20 m USGS 3DEP grid and connected relief mask constrain the cadastral query. The mask allows one standard error below a fitted floor when identifying connected terrain. The actual above-floor vertical uses the fitted floor. Idaho and Wyoming cadastral requests select only the parcel key. Wyoming requires positive assessment. Each parcel must measure at least 80 acres. Pairs and triples require at least 50 m of shared boundary per connecting edge.
- The screen excludes prior Western deck intersections, Census TIGER 2025 AIANNH intersections, and PAD-US fee overlap beyond a 1–5 m² tolerance for boundary slivers. It checks mapped USFS and BLM edges within 50 m. This is a conservative screen, not proof of ownership. TIGER road distance is measured to mapped road geometry and rounded up to metres.
- The shared criteria require 150 m vertical, a continuous 150 m descent at 15–25°, a mapped road within 1 km, no sustained pitch above 35°, a feasible cat route and at least three days of four-rider terrain capacity. A single relief or return miss of at most 5 m can qualify for discretion only with passing snow and capacity and every other gate met. No plot in this review qualified for that exception.
- Storm interval uses the nearest station to the window centre with eligible observations and a snow-depth event interval. Return and vehicle routes use the whole footprint. Capacity uses ski terrain above the floor.
- The terrain images are hillshaded 3DEP slope rasters. Purple begins at 25°. White lines trace cadastral boundaries clipped to 2 km around the plot, excluding the selected footprint. Only the fetched cadastral pages contribute context, so smaller lots and land outside a query can be absent. The neighbour data contain coordinates only.

## Reproduction

Run from the repository root with the project dependencies installed.

```sh
python scripts/snowrecon_wyoming.py
python scripts/snowrecon_wyoming_map.py
python scripts/snowrecon_wyoming_map.py --check
node scripts/check_snowrecon_wyoming.cjs
```

The first command reuses local inputs under `.west/wyoming` and the shared weather cache. Upstream records may change between downloads. The map builder consumes the completed local screening results. The offline check verifies counts, field allowlists, clip geometry, image hashes and gate evidence. The browser check uses local map assets and Playwright.
