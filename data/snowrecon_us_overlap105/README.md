# Forest boundary replay · 1 January 2027

[Phone cards](../../docs/snowrecon_us/overlap105/index.html) · [Native terrain](native.json) · [Operating land and public-source checks](operating.json)

No new lead. The best Wyoming return was 159.459716796875 m, but only five qualifying stations cover the lot. All 13 Elko footprints missed both vertical above floor and capacity.

## Source-by-source replay

[Fixture](fixture.json) · [Wyoming sources](WY.json) · [Oregon sources](OR.json) · [Nevada sources](NV.json)

The common export uses EPSG:5070 with matching precision for adjoining lots in each parcel layer. A point does not join two lots. Measure each public source against the untouched parcel. Keep every intersection up to 5 m deep, including the 4.9 m PAD-US and 0.1 m SMA fixture. A 5.1 m intersection trims only its own source for survey. A different source cannot inherit that trim.

The local implementation follows #668 at c5c1d9d3 for source isolation while it awaits merge. Its width check can reject a shallow overlap in a narrow parcel. Under the explicit v21.05 depth rule width is diagnostic. Six Nevada and three Oregon source observations had at least one width above 5 m with depth at most 5 m. The shared modules are unchanged.

| Prior records | Newly clear of boundary hold | Unchanged boundary disposition | Over 5 m on a source |
|---|---:|---:|---:|
| [Wyoming](WY-diff.json) | 262 | 121 | 73 |
| [Eastern Oregon](OR-diff.json) | 3 | 406 | 173 |
| [Nevada](NV-diff.json) | 0 | 4,645 | 641 |

These are source records. Overlapping reports repeat layouts. Nevada and Oregon include coverage observations that never became layouts. The change column concerns boundary eligibility only. The after field gives the remaining gate or the original inventory reason. Each row includes per-lot source depths. Source tables add widths, areas and retained footprint hashes. Survey-only results confer no rights.

- **#661** rechecked 301 Wyoming layouts. Of 299 boundary holds, 259 now clear the boundary and 40 exceed 5 m. All 259 are five-station near misses. The release of 41171510003100 reflects depths of 4.933062917720864 m on PAD-US and 4.932942265328357 m on SMA.
- **#667** rechecked the 15 prior layouts, all five remainders, 68 further options and 19 held lots outside those options. Three releases among the 15 duplicate #661. Eleven still exceed 5 m. The remaining layout was already a floor near miss. **#671** contributes 45 Wyoming options and three omitted over-limit lots. Active Wyoming surface records and county public neighbors were evaluated separately from PAD-US and SMA.
- **#662** covers all 24 Grant layouts. Of 17 holds, 14 remain. The new coarse returns were 56.3751220703125 m and 2.708251953125 m. The third had no connected descent. All three former fragmented singles have two pieces in the original export, with gaps of 18.247073977275146, 4.679201943614457 and 4.593295076240968 m. A real gap is separate from a public overlap. **#666** contributes 558 Grant and Umatilla coverage records. No new eligible combination emerged. No DOGAMI measurement was used.
- **#671 Nevada** covers all 5,286 range, source and APN observations with PAD-US, state, SMA and tribal checks. The original [gap ledger](../snowrecon_us_wy103/coverage.json) and [prior citations](../snowrecon_us_wy103/citations.json) stand. The inventory recheck does not constitute a new regional terrain search.

## Native diagnostics

Four distinct Wyoming layouts cleared S2-P and provisional S3 with no qualifying R0. Native returns on 41171510003100 alone and with 41171520003600 were both 95.8763427734375 m. Parcel 41171520003000 returned 109.418701171875 m. Parcel 41171510003300 returned 159.459716796875 m. All four have n = 5 and R² 0.9895205550133657. Capacity and vertical above floor remain unknown. All remain operating-land reviews with high assessed value flags.

Each Elko fit used its own footprint, six GHCN stations and a 2442.5921944246443 m floor. The strongest return was 169.3211669921875 m on 7290005. All 13 had 0 m qualifying vertical and 0 days of capacity. Three were survey-only trims, 7290032, 7290030 and 7520902. Failure is independent of steepness and ownership. No discretion applies. [Ruby 6510019](../nv91/README.md) remains a steep review. The earlier East Humboldt combinations 8120026 + 8340014 and 8120026 + 8120027 + 8340014 remain pending_lidar_final with 113,341 missing cells.

USGS 1 m produced 41 native window identity matches across 26,815,354 required cells counted per layout, zero missing. Two malformed TNM responses were recovered using overlapping products from successful neighboring queries. Hashes compare pixels, nodata, transform and CRS. The complete 5 m buffer is required. Routes, sustained steepness, exposure, road gap and travel distances accompany the measurements.

Elko ownership remains unverified. The statewide layer and partial county layer omit recorded party fields. The county GIS service returned HTTP 404. Of 57 alternate layers checked by count, only a grazing allotment intersected the envelope. The [state land GIS index](https://lands.nv.gov/gis-mapping-data) identifies public lands and original patents, insufficient to establish current private title. The assessor 403 was respected. Operating OpenSkiMap areas, runs and lifts did not intersect the 17 footprints. Neither distance nor the Nevada IRS file clears indirect control. No new lead requires a dossier. Deed restrictions, easements, winter and legal access and sale status remain unresolved. The 18 prior Wyoming and 48 Clearwater exclusions stay last.

## Replay

With the shared GIS environment and PYTHONPATH=scripts:data/gate76d run python scripts/snowrecon_overlap105.py with stages boundary, native and sources in fresh scratch. Run python data/s2p90/calibrate90.py > /tmp/overlap105/cal then the publish stage. Live services can change. Offline checks use python -m pytest -q tests/test_overlap105.py tests/test_wy99.py tests/test_private90.py and node tests/overlap105_browser.cjs. [Meter and sparse cleanup](disk.json) report 544,974,127 bytes total and a minimum pre-request sample of 20,295,872,512 free bytes. Shared tiles are preserved.
