# Northern Idaho · SEARCH-GATE-2

[Phone review](index.html) · [Near misses](floor_near_miss.json) · [Layouts and adjacent lots](sites.json) · [Window inventory](coverage.json)

The earlier regional verdicts in #551 and #563 are superseded. **Coverage is partial.** The transfer limit left 772 of 1,368 scheduled windows without complete 10 m inputs and halo. The unmeasured region remains open. No claim, score, tier, or rule change.

## Controls first

The shared implementation is pinned to 4b4a85e5bd7bef01148417313d1a97dce9e0ba1e. The [local replay](calibration.json) used the original #404 USGS products. The Sweet Grass path crosses Base and North. West enters the connected same-record trio, and Base plus East is also recovered. The site fit is 2236.420707153126 m. The coarse corridor ends at 2197.967595264326 m. Its 470.4073501808093 m return survived despite that lower base. Native lidar reproduced 482.558837890625 m return and 804.4054647218741 m supported vertical. Both cat and return avoid sustained steep terrain. The trio ranks first under steep review. The Yellowstone Club control is excluded and sorts last.

The ten matched controls include overlapping layouts from the shared calibration. Replaying Sweet Grass used the unrestricted 523.6298773982471 m proxy denominator. The median lidar/coarse ratio is 0.7617123451188657 and p90 is 0.9306833983331612. The unchanged 150 m target therefore screens in drops from 161.17188752764642 m on the 10 m graph. These are ranking statistics only.

## Earlier sites and blocks

We checked 46 ranked sites, including all five #487 reserves, and 16 earlier #551 floor holds. The 46 ranked parents and ten #551 sites have five stations. The other six #551 sites have four. Eleven earlier measured layouts from #551 and #563 returned the same station floor on the rechecked parcel unions. Their lidar numbers are cited, not new measurements. The earlier 143.494384765625 m maximum still misses by 6.505615234375 m.

The ranked-site inventory records 440 parcel contacts including parents, with 301 distinct parcel keys. Records were compared in memory. Block numbers are local to each query. Unknown records never join. Of 674 distinct connected same-record sets of up to five lots, 558 require public-boundary review, four disconnect after clipping and 18 are larger reserves. All 82 remaining five-station options stay on hold. The other 12 one-to-three-lot options met R0 on their clipped footprints. The near-miss file lists 100 alternative fits including reserves and disconnected layouts. They overlap the parent inventory.

All 12 qualified layouts and three distinct near-miss comparisons received USGS 1 m measurements before new coarse work. Shared block windows cover each layout's own geometry and a 5 m data halo. The 3 m route grid uses native inputs. Exposure above the return uses native cells. Each measured parcel has separate PAD-US 4.0, Idaho and BLM SMA cuts, with width and depth tested against 5 m. All overlap was removed. The layouts use their own 60 km GHCN USS fits. Capacity and supported vertical are unavailable without a valid floor.

* Boundary RP62N02W110000A returned 171.4368896484375 m. Its five stations and r² 0.6440966208423616 leave it at `floor_near_miss`.
* Kootenai ASM-ID-EE6E217113BBA2B7 has five stations and r² 0.9037426925436824. The earlier four-lot return was 1.10302734375 m short on the seed floor. It spans two records. The qualified singleton 48N01E215000 independently returned 148.89697265625 m and provided only 1.959046535414374 days. Two misses preclude discretion.
* All 12 qualified layouts missed the return gate. Steep terrain remains a separate warning where a cat route and descent avoid it.

Operating footprints can exclude. Neither distance nor a non-club tax exemption establishes affiliation. The evidence records public cadastral and IRS checks, missing mailing information, improvements and high-value flags. Zoning, affiliation, title restrictions, winter access and sale status remain unresolved. No site advanced to rule 7 handoff. Travel figures are distances in km.

## Regional screen

The [search hint](hint.geojson) uses all published #551 nodes, including the near-fit buffers and qualifying station circles. We scheduled the whole original study region plus a 1 km halo, including areas outside the hint. Each 10 km window reads an additional 2 km on all sides. Only the origin determines which window owns a path. The entire finite elevation window enters the shared directed graph. The graph has no parcel, hint or floor cutoff. Three screened windows lie entirely outside the buffered hint.

The 596 complete windows yielded 28,938,614 qualifying origins. We kept the greatest drop per exact reachable bottom and ranked those 176,297 representatives by median-adjusted return. We tested the upper terrain of the highest 293 in order until 40 met both conditions. The [upper checks](screen.json) include the 253 rejected representatives. Shorter branches sharing a bottom were not separately ranked. A provisional floor comes from the nearest qualifying node. That distance can exceed 58 km and carries no site-level authority. Of the [40 finalists](corridors.geojson), 33 end below their provisional floor. Each is a terrain screen only. The 15 lidar slots went to previously reported sites.

Of the 40 corridors, 33 crossed only public land and one had no verified eligible lot. Six led to seven possible private starting lots. The [parcel checks](queue.json) list 33 layouts with separate PAD-US, Idaho and BLM evidence. Twelve Benewah layouts await lidar under this gate. None exactly matches a lot set in the [earlier lidar rechecks](../../../data/snowrecon_us_id_counties_follow.json). Eight larger sets remain in reserve, six lack a confirmed edge or verified inholding, four lack an R0 floor and two disconnected after clipping. Boundary RP61N02E184810A is a separate corridor near miss with n = 5 and r² = 0.6890767269917484. These comparisons have no lead status.

## Reproduction

Use a fresh dedicated SNOW_NEIGHBOUR_WORK directory, the project geospatial Python environment and shared station, access, OpenSkiMap, PAD and USGS caches. Run `python scripts/snowrecon_id74.py`. The earlier Idaho evidence is pinned to the #563 merge. Live parcel data and available shared tiles can change. The [meter](meter.json) includes calibration, source requests and three additional 3DEP tiles. The results apply only to the recorded windows.

Offline tests use `python -m pytest -q tests/test_search_gate2.py tests/test_id74.py` and `node tests/id74_browser.cjs`.
