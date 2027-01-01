# Summit and Nevada · 1 January 2027

[Phone review](../../docs/snowrecon_us/ut97/index.html) · [Summit dossier](../../docs/snowrecon_us/discretion-ut/summit-CD-729.md) · [Unsent manual batch](../../docs/snowrecon_us/manual-batch/ut-nv.md) · [Evidence](review.json) · [Acquisition checks](disk.json)

## Summit · Rule 10 unresolved

Prior Summit assessor URLs returned HTTP 404 and the two county map hosts timed out. UGRC lacks identity fields. The 2024 public assessment supplied a historical nine-lot group. The dossier records the operating comparisons, unresolved control, subdivision, building, title and travel checks. Comparisons use normalized entity equality for grouping, never a mailing tuple by itself. All identity inputs stay in memory.

On 1 m USGS Flaming Gorge terrain the historical group has 11 ordinary reviews, eight steep reviews, seven failures and one layout disconnected by clipping. No claims or promotions. The [scope list](scope.md) accounts for combinations without CD-729. Each route card distinguishes a parcel touching a road from the distance between the return endpoint and mapped roads. The route lines are diagnostics. They do not establish winter access.

## Nevada · no new upper survivors

[All 114 positive gap windows](windows.md) from the [166-window input ledger](../nv90/review.json) include even sub-square-metre gaps. The original largest individual gaps in m² were Elko 5745682.599838604 across 76 affected windows, Lander 628558.4446003616 across 17, Nye 267367.86722154473 across five and Humboldt 391914.00670714735 across 16. Margins overlap.

The State Engineer layer still described October 2022. ArcGIS item 7816480981d44f8fbc30a326144d32e1 pointed to the same service. No newer statewide release was found. County portal errors are in the ledger. The five alternate ArcGIS item IDs, modification dates and 61 window checks are under nv.sources and nv.windows. Two Lander sources covered 17 windows each, Nye five, Humboldt 16 and partial Elko six. Only usable parcel identifiers with geometry contributed. Added geometry in 38 windows does not prove title.

Reproduce the #627 input hashes. Subtract all nonprivate SMA including tribal land, PAD-US fee and known parcel geometry from SMA PVT. Screen the residual alone and then paths crossing from existing land into the added geometry or remaining gaps. The latter are private_by_exclusion terrain only. Keep the whole unmasked 10 m DEM for the upper test. No floor cut at the return bottom. S2 counts directed paths before endpoint deduplication. The paths touching gaps all intersected very small slivers. They do not represent distinct sites.

* **Toiyabe · no private corridor in covered windows** survived S3. Window 95 had 119 preliminary paths intersecting 0.001083229595416924 m² of added geometry. No other new S2 paths. County gaps remain.
* **Santa Rosa · no private corridor in covered windows** survived S3. Zero new S2 paths. The [prior run](../nv91/README.md) had 10,461 preliminary paths. County gaps remain.
* **Independence and Jarbidge** had 100 and 73 preliminary paths respectively touching unidentified gaps, zero S3. Ruby and East Humboldt had no new S2 paths. No isolated gap cleared S2. No new block qualified for 1 m, floor or downstream checks.
* **East Humboldt · pending_lidar_final** on 1 January 2027 for 8120026 + 8340014 and 8120026 + 8120027 + 8340014. TNM returned the same three products. No repeat measurement. The 113,341 missing native cells remain unresolved.

## Replay

Extend the [Utah environment](../ut85/README.md) with data/ut88, data/nv90, data/nv91, data/ut92, data/ut94 and data/ut97. Use a fresh worktree with the shared public terrain caches and a new .west/nv90 scratch directory. Run the Python files in this order.

1. summit97, dd97, contacts97, layouts97, avoid97. Stop on any exclusion. The alternate masks sustained cells on cat edges and both diagonal sides before rechecking the route.
2. union90, geometry90, mask90, sources97, portals97, alternate97, catalog97, nv97 fetch, nv97 screen, fill97, blend97. Use S2 0105f964 and S2-P a8a61903. The source table refers to public ArcGIS items by ID.
3. publish97, tables97, data/s2p90/calibrate90.py, pytest on the lane and gate suites, then node tests/ut97_browser.cjs. S2 and S2-P retain the Sweet Grass trio in steep review and exclude Yellowstone Club. All 70 lower-48 fit hashes match. No score, tier or shared module edits.
