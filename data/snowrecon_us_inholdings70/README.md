# Forest-edge search · Montana and Wyoming · 31 December 2026

No new leads or claims. The strongest 1 m return was 103.78515625 m on 06130415101010000, short by 46.21484375 m. The best Wyoming return was 64.7091064453125 m on 40172320000300. Its 147.24280857409212 m above the snow floor misses vertical by 2.75719142590788 m. Both cat and descent routes avoid sustained steep terrain, but neither site has a long enough intermediate return.

The two-lot Montana block reached 300.8021847277755 m of supported vertical with 89.38623046875 m of return, the same return as 18049606101010000 alone. The pair reaches a road and a high forest corner. Like the Sweet Grass trio it joins upper and lower land, but adding the second lot did not lengthen the return. All singletons remain in the comparison.

## How to read the evidence

* MT.json and WY.json store every 2 km node as two EPSG:5070 indices and a zero-based fit index. Multiply each coordinate by 2,000 for metres. Each fit lists its stations, n, r² and floor. The station dictionary includes GHCN USS identifiers and annual snow-day metrics. The published GeoJSON is the state-clipped union of qualifying cells with 1 km half-sides. R0 uses the shared positive slope, six-station and 0.4 r² gates within 60 km.
* The PAD-US 4 fee boundaries of the forests in run.json were clipped to those polygons before requesting parcel IDs. The 5 m query buffer may return outside or crossing parcels. Only wholly contained parcels entered terrain work. Inventory keys are service object IDs. The first exact prior parcel citation supersedes remeasurement. Missing identifiers, class exclusions, outside area, boundary strips and other holds remain in the inventory.
* The 10 m 3DEP tables only triage. No solo met both 150 m requirements. To check whether adjoining land supplied missing relief, the search retained all 15 anchors whose high cell was at least 145 m above the local floor, including low-relief lots. The rings record 86 directed neighbour checks, including point contacts. Four anchors exceeded 5 m on the state or SMA check. The other 11 lots produced 12 diagnostic layouts, including one connected same-owner pair. Ownership comparisons used public fields in memory. Block labels are local object IDs.
* Each layout has a new centroid fit after public clipping. Footprints are in longitude and latitude. The cards include native USGS windows, mosaic SHA-256, 3 m route analysis, 1 m exposure, and highest private cell within 5 m of both forest boundaries. State lidar was unused. No alternative state source qualifies without two independent passing areas. Distances are geometric, without a winter maintenance or legal access finding.
* Rule 10 uses pinned OpenSkiMap processing, IRS EO extracts and Montana cadastral comparisons. Two WY lots intersect mapped operating terrain and two more are within 5 m. A map miss cannot clear affiliation. Incomplete WY mailing tuples, parent entities, official zoning and built-out subdivision status remain unresolved. Montana subdivision flags indicate a populated field only. High value means at least three times the state sample median value per area. Wyoming improvement status is unknown. Title, exchange limits, easements, plowing and sale status remain unknown. No registry enquiries.
* Open the companion in docs/snowrecon_us/inholdings70. The audit is separate from scoring, claims and tiers. Overlapping comparisons are evidence only.

## Replay

Use the existing SnowRecon caches for GHCN, TIGER, PAD-US, roads, access and the pinned Montana operating-area extract. Start with an empty lane scratch directory. Run from the repo root in the project Python environment. Public service versions and responses may change.

```
python scripts/snowrecon_inholdings70.py mask
python scripts/snowrecon_inholdings70.py lines metadata inventory attrs exclude screen ground triage ring layers blocks
python scripts/snowrecon_inholdings70.py acquire measure travel cad
python scripts/snowrecon_inholdings70.py rule10 publish
python -m pytest -q tests/test_inholdings70.py
NODE_PATH=.west/node_modules node tests/inholdings70_browser.cjs
```

The meter recorded 1,350,117,690 bytes. Minimum logged free space was 35,619,803,136 bytes. Shared tiles remain in place.
