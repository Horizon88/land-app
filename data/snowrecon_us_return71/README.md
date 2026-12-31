# Montana and Wyoming return ranking · 31 December 2026

The v20.71 stop rule applies. No eligible layout reached 140 m, so there was no new lidar acquisition or Wyoming BLM and state-trust parcel search. This conclusion covers the #549 inventory only. The other Wyoming edges remain untested.

## What changed

* The highest eligible return was 121.91338469589891 m on 18049620101010000 + 18049621201010000, missing the lidar queue by 18.086615304101088 m. The best eligible Wyoming result was 87.60280097355962 m on 40172320000300.
* Two diagnostic layouts returned 140.0714501566024 and 140.06346227986933 m after clipping. Both retain boundary holds. The state layer crosses 04252926101050000 by 15.989116170625994 m in width and 04252926101060000 by 9.317758158983658 m. Neither lot is eligible under the 5 m rule. Clipping preserves a terrain comparison without removing that hold.
* The existing MT pair 18049606101010000 + 18049606101020000 retains #549's 300.8021847277755 m supported vertical and 89.38623046875 m lidar return. The own-floor 10 m proxy is 80.7214931129547 m. Adding 18049607101010000 gives 91.72036483576767 m somewhere in the union. It adds no qualifying return across the 802.7431048364989 m shared edge. Zero downhill links cross from the pair into the lower lot at the required grades. The other contact with this lot is point-only. No other same-owner lot directly adjoins the pair in the two recorded rings. The extra lot is cited in docs/snowrecon_us/mtid-gaps/shadow.json.

## Scope and method

The input is fixed to #549 at 68153e78821ddff8a05fc5077e2e2936ed35e6d3. The 15 high anchors are included in the 486 screened parcels. The 86 directed neighbour checks add 41 distinct records. Re-read only these existing object IDs from the same public layers to recover geometry and compare ownership in memory. The earlier lane scratch had been cleaned. The shared DEM cache was retained and missing windows were read through the metered reader.

The published R0 polygons were checked before terrain work. Five lots outside or crossing the mask, nine public or non-private lots and four PAD-US holds were excluded before grouping. The other 509 lots generated 832 comparisons, including every singleton. Same-owner subsets are connected by a shared edge or permitted overlap, up to five lots. The block field uses an object ID local to the comparison set. It has no meaning beyond grouping. Classes are coarse public-record classifications.

For each layout, recompute the GHCN SNTL fit within 60 km of its clipped centroid. Reproject 3DEP 1/3″ to 10 m. Remove cells below that layout's floor before finding the greatest vertical drop on a connected, wholly contained descent. Both cell slope and link grade must be 15–25°. The shorter path wins a tie in drop. Each window uses the shared reader's layout bounds, so resampling and the longest line can change with the footprint. The separate crossing check specifically requires a start in the original pair and an end in the added lot.

The first comparison clips PAD-US only. The final one clips available surface management and Montana state geometry too. Width and depth are checked separately on each lot. Twenty Wyoming query envelopes returned undetermined-agency feature 1120 whose geometry request returned HTTP 500. Those lots remain held. Their diagnostic shapes lack that feature, and the envelope hit alone does not establish overlap. The two operating and two near-operating Wyoming lots from #549 remain blocked. Other affiliations, zoning, title restrictions, easements, plowing and sale status remain unverified. Terrain evidence alone cannot promote a site.

## Evidence and replay

* records.json links each object to its original anchor checks and per-source measurements. footprints.json gives the clipped geometry for layouts with private area.
* docs/snowrecon_us/return71/returns.json contains all comparisons, descending by proxy, plus the eligible ranking, exact lines, margins and travel distances. A zero means no supported line. A null records no private remainder or no 10 m cell centre. The phone page sorts operating-land holds last.
* run.json records the meter, free disk checks, shared tile URLs, blocked surface layer and empty lidar queue. Claims, scores and tiers are unchanged.

Use the SnowRecon Python environment with the shared caches and a clean .west/r71 directory. The service snapshot and stop assertions deliberately fail on changed results.

```
python scripts/snowrecon_return71.py fetch ground rank
python scripts/snowrecon_return71.py layers verify_und classes finish publish
python -m pytest -q tests/test_return71.py tests/test_inholdings70.py
NODE_PATH=.west/node_modules node tests/return71_browser.cjs
```
