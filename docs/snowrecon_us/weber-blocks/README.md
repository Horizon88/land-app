# Weber same-record layouts and western rank follow-up

31 December 2026 · Diagnostic evidence on existing Plot Swipe cards. No changes to rankings, claims, gate definitions or tiers. All travel figures are for the displayed parent. No layout is proposed as a new lead.

## Weber

The #473 route with 406.765869140625 m return crosses three different recorded blocks. It remains a multi-owner comparison only. The original R0 floor is 2171.818154525809 m. The 11 USGS 1 m sources match #473. Native non-COG windows were checked pixel for pixel after lossless conversion. Routes use the shared 3 m analysis grid and #453 exposure uses 1 m cells.

The county parcel search and ownership pages produced the same block partition for all 11 IDs here and all 14 at rank 57. Only ordinals and classifications survive the equality comparison. A shared recorded name does not prove title. The Rule 10 full mailing match excludes block 2 and the multi-owner comparison as resort or club land. Reopen only with verification of an unrelated agent or manager. Blocks 1 and 3 remain unverified. The three-lot route cannot be promoted. Winter access, title limits, easements and availability require separate review.

The search checks every parcel touching any of the three original lots. Each comparison must include its own root, use one block, connect along more than a corner, and retain a connected private polygon after exclusions. Eight of 13 rooted combinations had disconnected geometry. Five were measured. The largest qualifying tier takes precedence, then a mapped road link, longer return and fewer lots. The ledger retains the original lot even when an addition performs worse.

- Block 1 keeps 230440009 alone. Matching 230440007 needs boundary review at 19.445588694412244 m depth. The single returns 398.128662109375 m but misses three-day capacity by 0.158022250822094 days.
- Block 2 performs best with 230440008 + 230440010 + 230440011. It reaches 3.1536888515502737 days but misses return by 27.99169921875 m.
- Block 3 keeps 230440012 alone. Its 2.8310546875 m return shortfall coincides with a capacity miss, so discretion does not apply. The road is 29.569460825878934 m away without a connected road link.

The site files include every evaluated gate, route traces, steep-cell hits, sustained runs, forest high points, exposure and residual coverage gaps.

## Other findings

- Iron remains ownership unverified. UGRC exposes private class and no comparable identity in the LIR fields. The official Trust Lands surface layer returned zero records in each parcel envelope. No blocked county host was retried.
- Rank 57 has two parent blocks. The new pair returns 157.697021484375 m with only 2.835919700203218 days. Three exact prior ledger entries are cited and two combinations are disconnected.
- Rank 71 lacks a qualifying R0 fit. Only existing terrain context is shown.
- Rank 73 has 15 exact prior ledger or claim keys. A prior entry is a citation only. No representative route was assigned to a different set of lots.
- Rank 79 requires boundary review at 10.429196118372674 m. The Rich layouts in #429, #435 and #440 use other parcels. Their results cannot resolve this parcel's incomplete lidar record.
- All five Idaho reserves have five eligible stations and no R0 floor. The cached Idaho OpenStreetMap area screen found no mapped overlap. Affiliation and plat checks are unresolved. No reserve was measured. Ranks 76 and 82 touch the earlier RP59N02W070001A site and were handed off for joint review. Ranks 83 and 90 are in Boundary County.

## Replay

Run `node scripts/snowrecon_weber_blocks.cjs` with the frozen ranking commit available. With a fresh private SNOW_NEIGHBOUR_WORK directory and shared GHCN, PAD-US, TIGER and Idaho OSM caches, run `python scripts/snowrecon_weber_blocks.py` in order with `collect`, `terrain` and `publish`. The acquisition meter includes #481's follow-up and diagnostic requests. The 2 GiB cap and 5 GiB free-space guard apply across workers. The sample log is in run.json.

Offline checks use `python -m pytest -q tests/test_weber_blocks.py tests/test_ut_verify.py tests/test_rank_w_mt_ut.py tests/test_exposure.py::test_picks tests/test_owner_blocks.py::test_benchmark_discovered_from_base_only`. Run `node tests/weber_blocks_browser.cjs` for both widths, decisions and pin persistence.
