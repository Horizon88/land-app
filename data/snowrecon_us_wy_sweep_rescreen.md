# Wyoming high ground · lowered-floor replay

[Cell report](../docs/snowrecon_us/wy-sweep/rescreen/report.json) · [Separate card shard](../docs/snowrecon_us/wy-sweep/rescreen.json) · [Original sweep](../docs/snowrecon_us/wy-sweep/report.json)

**Zero new sites.** None of the five cells had a previously routed row. The first three cells returned two new parcel IDs in total. Both were excluded before route analysis. Maximum supported vertical is therefore unknown. Cells 206 and 207 had no gate crossings and received no new parcel queries.

| Cell | Original → comparison floor (m) | Delta area (km²) | Outside mapped public and tribal land (km²) | Outcome |
|---|---:|---:|---:|---|
| 174 | 2653.22 → 2579.62 | 54.194 | 1.772 | 16490201821000 is multipart |
| 190 | 2386.96 → 2343.75 | 42.031 | 0.021 | No new records |
| 191 | 2576.67 → 2488.38 | 56.286 | 2.669 | 06530305503001 overlaps 13,426.48 m² of mapped public land |
| 206 | 2280.36 → 2270.59 | — | — | Existing rows only |
| 207 | 2248.80 → 2246.99 | — | — | Existing rows only |

The table rounds for readability. The report stores the full precision fits and limits. Each delta starts at the comparison floor plus 150 m and ends just below the original floor plus 150 m. All three original masks existed. One checksum-verified 1/3 arc-second 3DEP tile covered the scan. Pixel areas use the NAD83 ellipsoid.

Queries follow the original sweep's two-pixel boundary allowance. As a result the query footprint is larger than the area outside the exclusion mask. The final geometry check excludes all non-private PAD-US 4.0 fee classes and TIGER 2025 AIANNH intersections. A pixel outside those layers does not establish private ownership.

The statewide service received only delta polygons minus old query pixels, excluding 1,706 valid parcel IDs from the original Wyoming cache. Only parcelnb and geometry were requested. The two runs agreed on the counts and exclusions. No lots remained for adjacent growth, and no discretion or pass decision was issued.

Run `python scripts/snowrecon_wy_sweep_rescreen.py` with the original Wyoming sweep parcel cache, local snowline observations, TIGER and PAD-US archives. The station replay reads the accepted manual metrics and local GHCN inputs only. The published station set and all existing decisions remain unchanged. Review both output digests before updating the privacy pins.
