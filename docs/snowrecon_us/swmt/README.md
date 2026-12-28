# Southwest Montana mining districts

[Browse the plots](index.html) · [Ranked data](index.json) · [Run report](report.json)

This screen covers 21 selected search windows in six counties. It includes land regardless of listing status. District names describe search areas. They do not establish mineral rights, patented claim status or availability.

## Reading the results

The scan returned 6,738 distinct cadastral records. The sum of the window counts is 6,750 because some windows overlap. The mask, geometry, tax class and public land checks left 2,321 private candidate records across windows. These produced 6,638 single and combined alternatives. Of these, 578 reached route analysis. The other 6,060 fell short on road distance or total relief.

No alternative passed all gates or reached near. Of 547 routed failures, 486 first failed on the intermediate return, 30 on the snow line, 22 on capacity and 9 on sustained steepness. The other 31 passed the terrain, access-distance and transport checks, with insufficient stations for a snow line and therefore no snow-supported capacity estimate. They comprise eight singles and 23 assemblies using 45 distinct parcel IDs. Several alternatives include the same land.

The map shows the full candidate perimeter in white over Terrarium slope shading. Purple starts at 23° and pink at 35°. The numerical screens use 3DEP. The badge reflects the shared US gates. A plot link opens the same alternative directly. The 12-guest gross capacity field is retained for Western schema compatibility. Only the four-guest private model above the snow line is used for the capacity gate.

## Reproduction and limits

Run `python scripts/snowrecon_swmt.py` from the repository root with the project requirements installed. Keep the source caches to reproduce a snapshot. Removing them requests current public data, which can change. Each window JSON records bounds, fit inputs, counts and qualifying rows. Its GeoJSON has only plotted outlines, IDs and tiers. For combinations in multiple windows the index keeps the worse tier and omits any combination with a routed failure. Results are ordered by tier, Western score and ID.

1. Use the shared 60 km SNOTEL fit at each window center. Fourteen fits qualified. For the other seven windows, keep gross relief for screening and leave the snow line unknown. No station elevation substitutes for a fit.
2. Project USGS 3DEP one-third arc-second tiles to 10 m UTM 12N. Keep connected cells at or above the fitted line less one standard error, requiring 150 m of relief above the line per component. Request only intersecting tiles, 211 of 252 possible. A parcel must intersect the surviving mask and have its centroid in the window.
3. Query Montana Cadastral Framework layer 1 with a field allowlist and count reconciliation. Accept vacant land or improved property with an unambiguous 17-digit parcel ID and a valid single polygon. Exclude overlap with a PAD-US fee polygon above 0.005% of parcel area, with a 1 m² minimum tolerance and a 5 m² cap for boundary noise. Adjacency means within 50 m. Tax classification and this exclusion do not verify private title.
4. Include singles, all qualifying pairs and successively larger groups merged by longest shared boundary first. Each join needs at least 20 m of shared edge. Combined area is capped at 200 ha. This deterministic search does not enumerate every possible subset.
5. Reject alternatives beyond 1 km of a 2025 TIGER primary, secondary or local road or below 150 m gross relief before routing. Only 8.71% needed route analysis. The road measure does not verify a legal or plowed approach.
6. Use the Western 3DEP full-site return, steepness, cat, tracked, lift and view calculations. Gate snow-supported vertical and capacity with the shared US module. Use the closest station with a storm interval in the window's fit inventory. No gate thresholds change for this deck.
