# Alaska snow-line validation · AK-0

**No region is validated.** Keep Alaska unverified under R0. These diagnostics do
not add a Plot Swipe deck, change a tier, or authorize a substitute snow rule.

| Region | 25 km grid points | Qualifying fits | Largest local n | Operating controls and limitations |
|---|---:|---:|---:|---|
| Southcentral | 171 | 9 | 10 | Alyeska and Hilltop have weak regressions. Arctic Valley has five stations. None has a qualifying local fit. |
| Chugach | 44 | 0 | 4 | No eligible station within 60 km of Mt. Eyak. No qualifying low-valley comparison. |
| Interior | 28 | 0 | 5 | Moose Mountain and Skiland have zero and two eligible stations respectively. No separate Mt. Aurora geometry identified. Region-wide saturation is unproven. |
| Southeast | 21 | 0 | 1 | Eaglecrest has one eligible station. All seven nonempty cells are above the anchor, a saturation flag based on one station, insufficient for a regional conclusion. |

## Reading the evidence

The accompanying JSON records each station, each grid point, eight operating
control requests and seven independent low-valley comparisons. A null crossing
is unknown. A qualifying grid point cannot stand in for a ski area outside that
point. None of the seven valley comparisons has a qualifying local floor.
We require observable comparisons to validate a region.

- The inventory contains 78 AWDB Alaska SNTL sites. The same-state, unique
  1.5 km GHCN match yields 51 joins. Of these, 37 satisfy the shared metric.
  For the other 27 unmatched sites the AWDB start is shown, with unknown
  GHCN coverage. The live AWDB daily service timed out. No replacement series
  contributes to a fit. Flower Mountain started on 2017-08-10.
- The GHCN inventory supplies the SNWD period. The fixed-window field
  `complete` lists complete July–June seasons ending in 2017–2026.
  **Zero joined SNTL sites have all ten in that fixed window.** R0's
  `snowrecon_snowline.metric` uses the latest ten complete seasons with
  observations required in 2026, so `years` can reach further back.
  The annual table shows days at or above 50 cm and maximum depth in cm.
  COOP remains diagnostic. Low valleys use elevation ≤250 m and fewer
  than half the anchor days. This comparison subset never enters regression.
- The full-precision McCall anchor rounds to 113.24 days. Every local fit uses
  SNTL within 60 km, with at least six stations, positive slope and r² ≥0.4.
  The separate 100 cm depth crossing applies those criteria to median annual
  maxima. The lowest observed station reaching that depth is also shown.
  Control status uses vertical above the floor and the shared one-SE near
  band only for validation. No parcel gates or discretion decisions are run.
- Terrain comes from USGS Alaska IfSAR 5 m DEM windows. Base and top are
  terrain extrema within OSM winter-sports polygons, except for Skiland's
  two mapped chair endpoints. These are terrain checks, not surveyed runs.
  Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
  under ODbL, via the dated Geofabrik Alaska extract.

## Reproduction

Run `python scripts/snowrecon_ak_snowfit.py` with the repository geospatial
environment plus osmium 4.4.0. The JSON includes source references and the
dated extract digest. Daily observations and inventory sources can be revised.
Run `python -m pytest tests/test_snowrecon_ak_snowfit.py` offline to replay
the fits and verify lower-48 calibration and 17 fit files against 0c266ca5.

Disk log for 2026-12-29 on the build volume: 15 GiB available before,
12 GiB after, 168 MiB scratch including the dated extract. IfSAR reads used
one remote tile at a time with no local tile copies.
