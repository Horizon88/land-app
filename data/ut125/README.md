# Iron anchor group · v21.25

**IR01–IR14 · discretion · 0.827 m short · Rule 10 unresolved.** All 14 are terrain reviews only. IR01 is the smallest equivalent footprint. The single anchor D-0316-0319-0000 carries both selected routes and supplies 4.746506305052561 days. No addition improves the return or road reach. The four historic D-1143 layouts and their exclusions remain separate in #798.

## Native measurements and common evaluator

[Six new native checks](results.json) complete [the connected set](../ut124/layouts.json). The [serial mosaic](union.json) reproduces all six #798 native window hashes and covers all 9,523,621 required cells. We used the same aligned bilinear 3 m analysis grid from the USGS 1 m products. The [stop ledger](results.json) keeps the near misses as well as the longest path. There was no bottom-floor cutoff or snow mask.

The [14-row evaluator table](evaluation.json) includes full precision, all gates and seven travel fields. [Replayed inputs](inputs.json) capture the common capacity model, transport geometry and actual relief. Each row uses its own connected footprint. The six new rows follow.

| Layout | Capacity in days | Above 35° | Return m | Start minus floor m | Road m | Outcome |
|---|---:|---:|---:|---:|---:|---|
| IR09 | 4.746506 | 1.397% | 149.173096 | +57.710662 | 840.030593 | discretion |
| IR10 | 5.663376 | 1.029% | 149.173096 | +57.710662 | 840.030593 | discretion |
| IR11 | 5.663376 | 1.106% | 149.173096 | +57.710662 | 840.030593 | discretion |
| IR12 | 5.116286 | 1.110% | 149.173096 | +57.710662 | 840.030593 | discretion |
| IR13 | 4.979654 | 1.153% | 149.173096 | +57.710662 | 840.030593 | discretion |
| IR14 | 5.663376 | 0.961% | 149.173096 | +57.710662 | 840.030593 | discretion |

The 149.173095703125 m return is 0.826904296875 m short. Start 2972.2158203125 m exceeds the guarded 2914.5051582308542 m floor by 57.71066208164575 m. All full fits agree with the anchor fit. [Route intersections](roles.json) and the evaluator's cat-route lengths show zero use of the additions. The anchor already provides road reach and capacity. No D-0342 parcel earns floor credit.

The longest section over 35° is 50.911688245431414 m on each footprint, below the 100 m sustained threshold. The cat and return avoid sustained steep terrain. Exposure above the return is 6,092 m², reaching 49.518619537353516°. The common evaluator ran with M1 on. The sole miss was the return, so it returned ordinary discretion. M1b and #411 remain off.

## Public checks · 2 January 2027

The [original rings](../ut124/rings.json) and [extension contacts](../ut124/extensions.json) remain applicable. [Fresh comparisons](comparison.json) confirm one entity and full postal tuple on all five selected lots. The anchor has a high-value flag. D-0343-0000-0000 has a building flag. Unknown values remain unknown.

No entity or full postal match appeared among 890 tax records intersecting the state ski boundary. Eight reference records were incomplete. The nearest state ski boundary is 13,639.525761039315 m away. The earlier operating-area trigger remains open. [Permit and subdivision checks](layers.json) returned zero indexed permit polygons in the 60 km envelope and one subdivision polygon outside every lot. Permit distance, parent and development control and subdivision clearance remain unknown. No new Adams source was identified, so the #798 determination remains unresolved.

| Question | Finding |
|---|---|
| Recorded class | County fields confirmed grouping. The class could not be established. |
| Exchange and deed restrictions | Federal historic sale polygons overlap 2,297.4466515331546 m² of the anchor. No acquisition polygon returned. Restrictions remain unknown. The prior recorder and GLO access denials were respected. |
| Conservation | Both state and national easement searches returned zero records. Map coverage is unverified. |
| Winter road | [Segment chain](winter.json) follows the straight connector for 117.81 m on the anchor and 722.22 m on D-0318-0001-0000, another private block. Neither legal passage nor winter maintenance is established on either segment. The county road layer comes within 0.9743 m of the endpoint. |
| Sale | [Dated listing search](sales.json) found no matching inventory within 250 m. Availability remains unknown. |

No plot was newly reported to or picked by Edmund. No photo claim was made.

## Checks

[Controls](controls.json) reproduce the Sweet Grass trio. West is centroid_only for the selected return and cat route, as in #792. The separate alternate descent still crosses west. Sweet Grass remains unresolved. The [70 calibration hashes](calibration.json) match #798 byte for byte. Japan b71_r16 and the Weber 117 alias issue remain outside this lane.

In a fresh run directory use the earlier Utah dependencies and run native125, inputs125, sources125, diligence125, controls125, eval125 and report125 in sequence. The [meter](disk.json) logged 58,484,516 bytes and [serial tile use](tiles.json). Only marked scratch was removed. Use pytest data/ut125 and node tests/ut125_browser.cjs to verify the published snapshot.
