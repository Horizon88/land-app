# Montana · forest corners

[Phone cards](index.html) · [Sweet Grass](../sweetgrass-result/index.html) · [Acquisition totals](summary.json)

## Coverage

The #639 clipped tile cache was no longer available. The forest-edge engine has no Montana parcel source in its native inventory. Following the endpoint backup, we checked the archived [private-union digest](../site91/union.json), decoded all 4,026 [published S2-P traces](../site91/paths.jsonl.gz) and queried both ends. This is a sample of ranches along those returns. It cannot establish statewide absence or a ranch’s total legal acreage.

The [1,094 endpoint lots](lots.json) include 725 at most 5 m from a PAD-US USFS fee polygon. Of those, 557 had cached USGS 1/3 arc-second terrain. For each lot we used the forest-edge cell mask and measured the nearest distance from the highest selected cell’s rectangular footprint to forest, retaining its centre distance separately. [292 met the 5 m test](peaks.json). Missing tiles are recorded on 168 lots. West’s cell measures 0.9009776540697114 m to forest, its centre 6.044844921878252 m. The trio remains recorded together with its original result.

[Blocks](blocks.json) use common recorded names compared only in memory. Unknown groups remain separate. A point or a gap cannot connect two lots. A boundary or a shared strip at most 5 m deep can. Area is the union of the connected endpoint lots. The provisional product is square metres times the highest qualifying cell’s elevation above the group’s own R0 floor. Rows without a verified cell retain an endpoint proxy for context only. Among 85 groups with a verified corner, known group, qualifying provisional floor and at least one path outside the earlier shortlist, the first 20 received full checks. Display order puts known exclusions last.

## Site checks

[Neighbour rings](neighbours.json) extend two steps from each high lot, with a final check around each outer lot. All 115 connected layouts containing that corner and up to two additions were tested against the [lot cuts](boundary.json). We kept 47 prior cases by citation, 31 boundary reviews, 18 road gaps over 1 km and nine exclusions. Citations on individual lots include inventory references, which by themselves do not imply an earlier native measurement.

Each new layout must contain a complete archived return beyond the earlier top 40. The archived upper rise must reach 50 m and its high point must be at least 150 m above the clipped layout’s own floor. The shared return search never tests the bottom against that floor. These coarse traces only select [native checks](layouts.json). We use USGS 1 m window identity checks and the shared final gates. A sustained steep run gets separate cat and descent checks. [Near misses](near.json) stay outside the candidate list.

[Land checks](land.json) compare operating footprints, direct operating names and complete entity and mailing tuples against controls and [operating parcels](operating.json). Big Sky and Bridger Bowl supplied operating polygons for the reference comparison. Yellowstone Club and Madison have explicit controls. Moonlight Basin had no independent polygon in the reference comparison. Negative map and tuple checks leave indirect control unresolved. No new lead is reported. Access, title and availability remain unverified. All travel fields are kilometres from the layout. The Sweet Grass shape comparison is descriptive only.

## Reproduction

Run the following with the original public data caches and the project Python environment. Live source updates can change results. Network acquisition logs include interrupted and development requests. Each GET checks disk space and is metered. The field work was split into two batches, with the last twenty lots in the tail log. A clean run can process all lots together.

```
python scripts/snowrecon_corners97.py endpoints groups peaks rank rings
python scripts/snowrecon_field97.py layers screen layouts travel
python scripts/snowrecon_native97.py
python scripts/snowrecon_report97.py
```

For the independent Sweet Grass supplement, compile the local OCR helper as documented in its source and run `snowrecon_sources97.py discover inventory more alt catalogs minutes scans`. Public URLs, dates, status codes and failed attempts are in [the source log](../sweetgrass-result/sources97.json). The dated interpretation of those records is maintained in Markdown. Regenerate the phone page with `snowrecon_phone95.py`.
