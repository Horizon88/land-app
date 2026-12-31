# Western lidar index recheck · 31 December 2026

Open [the table](index.html) or [the per-site records](index.json). All 13 prior audits closed on 31 December 2026. Each dated `no_new_product` means no newly usable product in the indexes successfully queried. The Washington DNR endpoint returned 403 on the only probe. The AWS resources file returned 404. The public Hobu catalog mirror provided the EPT footprints, with unknown publication dates. A missing entry in that mirror cannot rule out later releases.

## What was checked

- The National Map 1 m DEM and LPC queries include the published layout plus 5 m and the bounding rectangle of any published routes. Additional searches include the previous analysis windows. A timed-out Lewis point-cloud route query completed in two halves. Results are deduplicated by source ID. Every returned DEM filename appears in its earlier evidence directory and predates closure. No raster or point data was downloaded.
- Envelope coverage counts 1 m UTM grid centres in the buffered footprint and route rectangle, separately by project. The project share is an optimistic index estimate. The earlier valid-data measurements use the original grid, cadastral precision and sometimes a larger search area. Their cell counts are kept separate. In particular, rank 135's original search included adjoining land. Its seven-lot parent is comparison only. The [rank 324 single](https://github.com/Horizon88/land-app/blob/1f62fed6eeb8d2edc2fc84c457d4b97df6c7cf87/data/snowrecon_us_rank_mt65/324.json) uses the earlier four-lot search window for index discovery. Pierce 0718201000 uses the PNW footprint of the same parcel.
- Washington's earlier [ground controls](../../../data/snowrecon_us_wa_lpc/README.md) still apply. Older clouds from another survey cannot supply same-project LAZ. Jefferson's [14-cell control](../../../data/snowrecon_us_nv_mt_lidar/README.md) failed. Montana State Library project and tile layers provide acquisition dates where available. The statewide Phase 6 project remains in progress. Its USGS points published 22 December 2026 were already identified in the [Deer Lodge audit](../../../data/snowrecon_us_rank_mt61/README.md). Both state DEM alternatives failed at least one independent control. The Alaska DGGS spatial query returned only Arctic DEM and IfSAR.
- A fresh native DEM would require pixel identity. A different DEM needs two independent controls with vertical and return differences at most 0.5 m and unchanged sustained steep class. Same-survey point substitution needs class 2, at least 99% coverage and the strict paired control. No source qualified. No terrain, boundary, owner, affiliation or promotion decision was reopened. Existing routes and smaller layouts remain intact.
- R0 uses the centroid of each published union and the cached 60 km GHCN station set, including AK-0b for Kenai. The frozen b9b95575 replay ended at 962. Of 25 Utah rows after 560, only rank 591 missed the fit threshold. The backup is station counts and fits only. Getting-there distances use the existing plot inventory.

## Replay

Use a new private scratch directory and the shared SnowRecon Python and Chrome environments. The collector accepts only index endpoints. The meter records response payload bytes and disk checks before requests. The per-site cleanup removes only logged scratch responses.

```sh
work=$(mktemp -d)
python scripts/snowrecon_lidar69.py "$work" collect
node scripts/snowrecon_lidar69.cjs > "$work/replay"
python scripts/snowrecon_lidar69.py "$work" publish --clean
python -m pytest -q tests/test_lidar69.py
node tests/lidar69_browser.cjs
```

This is a dated recheck. A changed source or control requires a fresh assessment before republishing.
