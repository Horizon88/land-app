# Montana return ends · 2 January 2027

**One steep terrain review, no verified lead.** [Open the twelve cards](index.html) for each outline, route and airport and town distances. Distances to a road do not establish legal access.

## Park County · 49025917401010000

Crazies rank 45 is the archived search region, not a mountain identification. The nine-station floor is 2119.184588414473 m (r² 0.8350775455461595). A 153.733154296875 m return begins 257.1738100230268 m above it and ends 386.1262130425814 m from a mapped road. Of 94,062 endpoints, 29 meet all three thresholds. Supported vertical is 410.6567201792768 m and modeled capacity is 3.857875711191007 days.

* **Terrain** — 8.709925801483969% exceeds 35°. The longest sustained section is 176.698484809835 m. Both mapped routes avoid sustained steep ground. The exposure screen identifies 500 m² of potential overhead source terrain. Avalanche safety is unknown.
* **Block** — the lot touches national forest. All eight contacts were checked. Four share an edge and four touch at points. None supplies a same-group extension. PAD-US overlap 6.496547815990892 m wide was trimmed. The 0.9649856912980136 m state overlap was retained.
* **Resort and club review remains unresolved.** [Direct comparisons](rule10.json) used operating OpenSkiMap geometry, recorded entity and mailing matches, the subdivision field and controls for Yellowstone Club and Big Sky. Across 15 operating areas, 1,978 parcel intersections supplied 1,766 complete pairs. The closest mapped operating feature was unnamed, 30358.998425292495 m away. No direct match, subdivision trigger, improvement or high-value flag. Indirect control and unrecorded subdivision ties are unknown.
* **Title and access** — recorded class is ranch entity. The state, Montana Land Reliance and NCED queries each returned zero mapped easements in the parcel envelope. See the source URLs and results under diligence in [the measurement table](layouts.json). Deed and exchange limits, legal passage, winter service and sale status are unknown. No claim, promotion, purchase or inquiry.
* **Getting there** — nearest strip 15.0 km, public airport 15.0 km, scheduled service 52.9 km, major airport 459.4 km, town 55.4 km, population of 50,000 within 62.0 km and 100,000 within 196.9 km.

## Coverage

[All archived ends](ends.json) keep the original ranks above 40 and the 10 m drop multiplied by the matched median 0.7617123451188657 and p90 0.9306833983331612. These are estimates. The original search was neither rerun nor clipped to a snow mask. The native search considers all stops, independently of the archived trace.

| Search region | Ends | Prior layout | Qualified preliminary fit | Near fit | No floor | Other or excluded |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Crazies | 989 | 158 | 267 | 119 | 222 | 223 |
| Front | 146 | 14 | 2 | 19 | 92 | 19 |
| Castles | 32 | 0 | 1 | 4 | 25 | 2 |

Coverage means the trace crossed a subset of an earlier measured parcel set. It does not transfer a verdict to the trace. See #611, #696 and the forest-edge failure records in 7c50324f5. The unreachable #378 reference at Front rank 176 had no measurement. The Phase 4 window returned zero valid samples with 1,986,326 required cells missing. Phase 5 gave no matching object and the final TNM query returned HTTP 504. Keep it pending, including property flags. No regional negative follows.

[The 178 blocks](blocks.json) use the #656 endpoint inventory and complete line crossings from the archived #639 traces. Missing outline coverage required bounded Montana DNRC windows. There were 5,608 cadastral records, with identity comparisons in memory. [Neighbour checks](rings.json) require common recorded group and positive edge. All 26 five-station blocks retain their sixth-station distance. The 51 Sweet Grass comparisons never entered selection. The Park pair, 180496, Ravalli, Broadwater and MT96 were excluded. The #724 reported-site audit and #784 block work remain prior evidence.

Of 76 blocks meeting the initial station test, the desk comparison prioritized distinct lots by calibrated return, with at least 145 m provisional upper clearance. We inspected 12 in Crazies, two in Front and one in Castles. [Boundary checks](boundary.json) apply #668 separately by source to 36 lots from one export. [The 34 layouts](roles.json) include 19 additions without demonstrated need, two fragmented cases awaiting component review and one beyond road reach. Layouts are ordered by median return with forest contact and fewer lots preferred at ties. The remaining untested ends are marked pending or carry the exact desk result.

[Native windows](native.json) used nearest-cell checks on 1 m USGS sources, with 36,061,529 valid comparisons and zero differences. The #689 search enumerated 739,233 endpoints on aligned 3 m grids derived from the eleven complete windows. Ten layouts lack a 150 m return ending within 1 km of a road. No below-floor start receives discretion. Rank 78's extra lot raises capacity from 2.4752079623843515 to 3.5108591303332615 days without changing the floor. At rank 108 the nonessential lot receives no credit. The route-only floor of 2159.2799002961187 m governs. The combined 2189.1775137133463 m fit is diagnostic only.

## Verification

Run the offline tests from the repository root with the project environment and scripts on PYTHONPATH.

```sh
python -m pytest -q tests/test_ends123.py tests/test_sweep122.py tests/test_mt121.py
node tests/ends123_browser.cjs
```

For a new dated acquisition use the marked scratch directory in snowrecon_sources120 and set SNOW_NEIGHBOUR_WORK to its absolute path. Run the cached data/s2p90/calibrate90.py into cal.log. The functions in snowrecon_ends123 run in phases. Use acquire, desk, stage, masks, shortlist, products, indexed, retry, supplement, castles, native, measure, land and diligence. Use front, shortlist, products, retry, indexed and native for the separate access gap. If incomplete, use front_index and front_catalog before native and measure. Run guards, publish and finish. New data require rechecking the source-specific fallbacks and results. [Meter](requests.json), [range requests](ranges.json) and [tile cleanup](disk.json) record this run. No shared tiles or automated workflows changed.

The known global dossier stop at snowrecon_b71_r16.html and the Weber 117 alias on other bases are outside this work. The targeted registry test passes here. Sweet Grass, Adams and the separate photo work are unchanged.
