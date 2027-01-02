# Pierce and the Washington Cascades · 2 January 2027

**No verified lead.** Pierce remains pending lidar. Five of twelve new native checks produced complete measurements. All five returns fell short. Seven layouts still lack complete usable coverage.

## Pierce first

The [previous lane](prior.json) finished with three alternatives on one Baker loop held for review and no eligible new Wallowas or Umatilla candidate. The Pierce [five-lot record](pierce.json) follows the archived FSE-309 geometry. The TNM catalog request returned HTTP 504. We checked the USGS public bucket directly, including legacy one-meter filenames across [26 Washington projects](projects.json). Only King County 2021 B21 intersected the site. The 1 m tile returned **0 valid cells out of 9,982,855** inside the original unbuffered footprint. The older lidar69 count includes a buffer. The [DNR portal](https://lidarportal.dnr.wa.gov/query) previously returned [HTTP 403](../../../data/snowrecon_us_finish_pierce_ut.json). We did not retry an access-denied service. No alternative survey was used or credited with controls.

Pierce County polygons each matched more than 99% of the corresponding archived shape. The original and new retained geometries give the same 19-station floor, 1,124.787501 m, r² 0.620574. The [earlier 10 m comparison](../../../data/snowrecon_us_wa_north_follow.md) considered 25 smaller layouts. The new table keeps each fit, all component areas and adjoining edge lengths. The county source has no recorded ownership comparison field. Contiguity does not verify common ownership. The historical 159.32 m estimate cannot establish terrain, access, capacity or avalanche safety.

No ski permit, PAD-US easement or NCED overlap appeared on the Pierce footprint. The nearest mapped operating feature is 17.261 km away. No direct title, indirect club, estate, exchange, winter maintenance or sale determination follows. See [mapped evidence](overlays.json), [travel](travel.json) and [summit metadata](peak.json). Frog Mountain is the nearest GNIS summit to the 10 m high point. A ridge connection is unverified. Commons search returned a service error and geographic search found zero files within 2 km. Photo status remains unknown.

## Forest corners

The [inventory](inventory.json) covers the 3,788 Washington components in [corners104](../corners104/README.md). The [exclusion ledger](excluded.json) identifies 429 King contact-only blocks, 2,740 unverified blocks, 190 government blocks, 157 citations and the separate 24 unverified Garfield and Columbia roots.

We recovered all 558 parcel features for 272 eligible blocks from the three county sources in snowrecon_west104. We compared records in memory and kept only anonymous outcomes. [Boundary measurements](cuts.json) use each original polygon against fee, state trust, tribal and SMA sources. Width and depth at most 5 m retain the overlap. Larger cuts retain the remainder. [Edges](blocks.json) require positive shared length after cuts and a matching comparison. Each [layout](layouts.json) uses its retained component containing all members nearest the archived corner. The seven travel distances use the retained layout center.

Of 669 layouts, 51 were floor near misses, 78 had no R0 floor, four were disconnected and two had zero 10 m cell centers. Of 534 coarse screens, 474 missed the ranking screen. The [remaining 60](ranking.json) include [three earlier native results](cited.json), 45 below selection and 12 new checks. The ranking uses the calibrated median with priority for 145 m of available height and one selection per block before repeats. The p90 must reach 150 m. No snow mask clips or excludes land. Lower endpoints may lie below the floor.

[Route-only fits](guard.json) withhold unproven additions from the floor. The five-station route in 53057-380 + 399 + 469 has its sixth station at 60.143281 km. Its native check is coverage evidence only. The 53061-272735 combination has a lower route-only floor of 919.087274 m versus 971.172515 m on all lots. The longest return starts below both. No layout comes within 5 m of 150 m even without a floor test.

## Native evidence

| Layout | Longest return (m) | Shortfall (m) | Start minus full layout floor (m) | Road at that stop (m) |
|---|---:|---:|---:|---:|
| 53057-2610 + 2750 + 2892 | 128.547729 | 21.452271 | +274.629942 | 2175.796096 |
| 53057-2127 | 125.233032 | 24.766968 | +27.845518 | 1379.485270 |
| 53057-1052 + 1230 + 1234 | 92.643860 | 57.356140 | −166.889439 | 1079.687265 |
| 53057-3354 | 131.690796 | 18.309204 | −93.805259 | 5857.222774 |
| 53061-272735 + 272745 + 272772 | 41.601685 | 108.398315 | −214.940581 | 640.168691 |

The [native ledger](native.json) retains every product, spacing, valid count and #689 endpoint result. Two incomplete and five zero-usable-cell layouts remain pending. Fifteen Glacier Peak header checks failed the exact 1 m spacing requirement inherited from #104, including 1.0000000000000233 m. They were never resampled or counted. No complete measurement warranted a route package. Steepness was not a rejection criterion.

[Adjoining parcels](neighbors.json) include all intersecting county features for each selected layout. Mail comparisons remain unavailable. No selected lot triggered the improvement or high-value flags. The [Nordic trail](signal.json) crosses 53061-319021 for 873.946191 m. Its backcountry classification and absence of linked ski areas do not establish resort control. PAD-US and NCED indicate approximately 4.391 km² of easement on 53061-272735 + 272745 + 272772. Terms remain unknown.

## Verification

The [meter](disk.json) records one native tile at a time and cleanup of private scratch. The Skagit cache repair used only required 10 m ranges. Two late proxy rows were replayed after the initial guard audit. One header entry was reconstructed from the observed log prefix and validated range. No throttling occurred. The shared cache, gates, claims and workflows are unchanged. Sweet Grass and Adams remain unresolved. The existing Japan b71_r16 and Weber 117 alias issues are outside this lane.

Run the offline tests in tests/test_wa124.py and tests/wa124_browser.cjs. A fresh data run uses snowrecon_wa124.run() with an empty lane output directory and the established cache. Then run snowrecon_publish_wa124.py and scripts/dossier_targets.mjs. Live county identifiers and service responses may change.
