# Southern Washington forest edges

**One new Lewis County site is pending lidar. No new confirmed pass.** The two-lot representative is [FSE-289-WA-A5A35121B8C52BC3](../../../index.html?plot=FSE-289-WA-A5A35121B8C52BC3#snowrecon-fs-edge). Three overlapping layouts share this card. All three still have holes in the USGS 1 m coverage after a second read. The card shows 10 m measurements. Private title and common ownership are unverified.

The rerun corrects the initial search in two ways. It checks narrow public overlaps after removing the public ground. It follows #325 by counting only lots from passes, discretion decisions and R2 shadow sites as known. An earlier failed screen or a lidar claim alone does not establish a prior lead.

## Coverage

- 13 Washington-intersecting R0 cells south of 47° by centroid latitude, ordered by fit error. Three centroids lie across the Oregon border. Only Washington parcels were queried. All 4,438 parcel appearances matched service counts along 1,225.34 km of PAD-US 4 forest boundaries.
- Washington Current Parcels supplies no owner field here. Blocks use contiguity only. TIGER AIANNH excludes reservations. Public strips at most 5 m wide have exact erosion widths, areas and penetration depths in the ledger. For 529 of 531 strips the remaining ground contained a DEM pixel centre. One footprint was fully public and another had no remaining pixel centre. Both have diagnostic gross touched-pixel maxima only.
- Nine strip records qualified as high corners, bringing the total to 19 records on 15 distinct lots. Each had forest contact within 10 m and a DEM maximum at least 150 m above its cell floor. Four adjoining-lot rounds cover connected extensions up to five lots, without an area cap or clipping lots at grid edges.
- The shared builder routed 19 singles, 46 pairs and 144 triples first. Where these failed the coarse screen it also routed 78 four-lot and 206 five-lot layouts. All 493 have an outcome. There are 49 known variants, 422 other coarse failures, 19 lidar failures and three pending layouts.
- The 22 new steep-review layouts went to USGS 1 m COG windows on the shared 3 m routing grid. Each footprint is assessed independently. The three Cowlitz EO returns measured 96.32391357421875, 101.44940185546875 and 89.656005859375 m on lidar for IDs ending in 2439395B7BE4A6C4, 09A4445456F5C024 and 0D75BD7F852547F5 respectively. None clears the 150 m threshold or its 5 m discretion margin.
- Lewis County's representative uses 034917001000 and 038044002000. Its coarse vertical above the floor is 396.3843060541901 m, return 235.9385744076278 m and capacity 4.486685957673615 days. Both routes avoid steep cells. Mapped road distance is 0 m. Legal and winter access are unknown.

[Report](report.json) · [Retries](plan.json) · [Ledger](../wa-south.ledger.json.gz) · [Card](../wa-south.json) · [Due diligence](handoff_dd.json) · [Getting there](access.json)

Run `python scripts/snowrecon_fs_edge_wa_south.py` with the Washington PAD-US and verified travel caches, openpyxl and access to the public services. Run `python -m pytest tests/test_fs_edge_wa_south.py` offline to verify the evidence.
