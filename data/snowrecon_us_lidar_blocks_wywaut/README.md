# Western block lidar evidence

## Wyoming first

The #325 ledger has 30 blocks and 63 layouts. All 63 failed the original 10 m screen. Forty stopped on vertical, 21 on return and capacity, one on road distance and one on return alone. Sublette parcel 30142030001000 measured 144.5185546875 m of intermediate return, short by 5.4814453125 m. No Wyoming layout qualified for a 1 m check. The report retains every layout and its original reason.

## Washington

The 291 pending layouts include the new Pierce pending site. Adding the three published steep-review representatives gives 294 layouts in nine connected groups. Two King County representatives retain the earlier steep reviews. Two groups have failing references. Four require another attempt because products were incomplete or unsuitable for window reads. Only the Pierce pair 0616231000 + 0616241000 had an empty USGS index. Its original 10 m review remains in place.

## Utah

The 882 pending layouts plus the new Wasatch near case give 883 layouts in 18 groups. Seven references are confirmed, two confirmed with steep review, five fail, one weakens to discretion and three await usable coverage. The Iron and two Weber gaps have overlapping UGRC DEM index tiles. No state elevations were downloaded.

Three fresh route measurements appear in Plot Swipe with the original tiers.

- Morgan 00-0002-2168 + 00-0002-2176 has a 180.100830078125 m return. Both routes avoid the steep cells despite a 197.220346110533 m steep run. The second parcel already appears in a published pass. This is a variant, with common control, title, easements, winter access and sale status unknown.
- Wasatch 00-0009-9692 measures 149.660400390625 m of return. The shortfall is 0.339599609375 m. This supports discretion only.
- Wasatch 00-0010-1449 + 00-0010-2181 + 00-0021-2419 supports 2.346174122143292 days, below three. No intersecting private road was found.

No new site qualifies for the next diligence round.

## Interpretation and replay

Within each county, transitive lot overlap defines a group. The union is a coordination key. Only the reference footprint was measured. A proposal inherited by another layout does not verify its geometry or access. The original lot graph, exclusions and exact accepted strips remain in the #325 state ledgers.

Published block cards take priority. Earlier measurements must be entirely within the group. When several match, prefer confirmed evidence, then a prior site reference, fewer lots and identifier. For unmeasured groups start with new priority rows, then fewer lots and longer return. The shared registry adds 20 disjoint keys. Seven groups link to prior #327 claims instead of claiming that land again.

Run the builder with an empty scratch folder and the #327 commit 3450a360f302c1d6a4569ac69baadc6fff2e2d1d available to git show. It checks public geometry against the original centroid, uses the TNM catalog before any raster window and runs #315 on the same 3 m analysis grid as the #291 regression. Source elevation is 1 m. An empty index is distinct from an incomplete or unreadable surface. The latter stays pending. Missing private road evidence never proves legal access.

    python scripts/snowrecon_lidar_blocks_wywaut.py "$SCRATCH"
    python -m pytest -q tests/test_snowrecon_lidar_blocks_wywaut.py
    node tests/lidar_blocks_wywaut_browser.cjs

Metered reads used 46,375,864 bytes of 2 GiB. Free space started at 27,682,500,608 bytes and stayed at or above 27,523,309,568 bytes during metered reads. Scratch occupied about 10 MiB.
