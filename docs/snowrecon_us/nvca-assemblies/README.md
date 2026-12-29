# Nevada assemblies

[Plot Swipe](../../index.html#snowrecon-nvca-assemblies) · [Seed decisions](seeds.json) · [Assembly evidence](report.json)

No assembly passed or qualified for discretion. The two cards are rejected examples, one per binding gate. They are available for review in Plot Swipe.

## Coverage

The source decks supplied two existing Nevada-side Carson passes and no Nevada-side Truckee plots. The Truckee rows were in California, including those in Nevada County. No California parcels were requested. The Nevada sweep supplied no new rows.

The shared 60 km R0 fit qualified the East Humboldt pair 7550019 + 7560007. Of 319 connected expansions, 116 failed vertical above the snow line. The remaining 203 had no qualifying centroid fit and independently failed return. The longest measured return across all 319 was 106.57095139311332 m. The shared evaluator records the known failure even where the floor is unknown.

All four Ruby return-bound rows had only four stations under the shared fit. Three intersected non-private fee land. The remaining pair, 6500009 + 6500011, produced 13 diagnostic assemblies, excluded from screening totals and Plot Swipe. The older Jarbidge fit did not qualify on the shared inventory and its parcel also intersected non-private fee land. The original decks and their decisions are unchanged.

## Method

From the repository root, run `python scripts/snowrecon_nvca_assemblies.py build` with the Nevada PAD-US 4.0, TIGER 2025, weather and terrain inputs used by the Nevada and Truckee builders. At least 5 GiB must be free. Scratch is capped at 2 GiB. USGS 1/3 arcsecond tiles are processed individually. Only newly downloaded tiles are deleted.

The statewide cadastral request uses APN, Acres, County and PIN. Each search starts 4 km beyond the seed and expands if a member that could still grow crosses the query boundary. A valid single polygon, no positive-area non-private fee overlap, and no intersection with tribal land are required. This is a private-land proxy. Title, access rights and winter road conditions remain unverified.

Each addition must touch an existing member along at least 20 m of boundary in UTM 11N. The search stops at five parcels. The report records each addition and edge length. Existing passes and Ruby plots are protected from republication. The terrain screen uses the shared 10 m grid, four-rider capacity, 150 m vertical and return thresholds and unchanged discretion rule. An unknown floor cannot qualify for pass or discretion.
