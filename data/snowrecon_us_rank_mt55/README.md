# Montana follow-ups and ranks 51–89

This is a terrain comparison for review. The source tiers, lidar claims and scoring are unchanged. The Madison exclusion changes the displayed land status on all ten Clearwater layouts containing the matched parcel.

## MT-O19

The original #479 triple plus 13187102201010000 has the same grid hash and two native USGS windows as #479. Public overlap depth / width (m) on the added lot is 5.658343741315706 / 5.662471956289904 in PAD-US, 1.257872821373124 / 1.26009567725797 in BLM SMA and 0.04742620275123727 / 0.04734205680162737 in the Montana layer. Width estimates the diameter of the largest inscribed disk by inward buffering. At least one source is within 5 m, allowing a terrain comparison only. Any source over 5 m puts the layout in boundary review. There is no eligible selection. The best key identifies the terrain comparison for survey only. Return is 145.2567138671875 m and snow-supported vertical 83.16089246683623 m. The two misses of 4.7432861328125 m and 66.83910753316377 m fail.

The wider block contains 11 lots. Of 92 new connected alternatives with at most five lots, 47 cannot reach 145 m even at the highest cell above the R0 floor. We measured three triples and two four-lot extensions of the previous best. The 40 other larger variants remain reserves because a three-lot layout clears terrain. See higher.json for each reason, neighbour ledgers, exact measurements, exposure and routes.

**Boundary review** (steep terrain review on terrain alone) for 13187103101010000 + 13187110101010000 + 13187115101010000. Return is 172.4990234375 m, vertical 180.26880262308623 m above the 1907.3879356581638 m floor and capacity 4.323673283910792 days. Both routes avoid sustained steep cells. Terrain over 35° covers 13.99843920511633%, with a 124.24264068711929 m longest section and 183 m² of exposure above the return. PAD-US depth on the high lot is 7.014155498347245 m versus 2.1847287057165827 m in SMA and 0.14487677363345217 m in Montana. The 179.29998685665922 m straight-line road gap becomes 2379.6458864299407 m on the terrain link limited to 25°. Legal and winter access, owner type, title and exchange limits, easements and sale status remain unknown. No improvement, high-value or resort reference flags on these three lots. See handoff.json for UsaD. No promotion.

## Madison and the new ranks

Rank 41 is **not a lead: resort or club land**. Parcel 25042620101010000 matched a complete mailing tuple including unit where present. This is a screening signal, not proof of corporate control. No mapped intersection, shared agent, association or improvement flag determined the exclusion. No lidar was run. County subdivision intersections are in madison.json. Public land-use zoning remains unknown.

The in-memory reference uses #477's 39 operating polygon proxies and the three Yellowstone Club controls. Exact intersections retained 2,416 of 3,217 envelope candidates. Points and open piste members do not establish membership. Identity comparisons use exact normalized entity or complete mailing tuple. The other two Madison blocks had one non-match and one incomplete record. No identity values are retained.

Only rank 80 (MT-O211) of the 15 new ranks qualified at 60 km, USS stations only, n ≥ 6 and r² ≥ 0.4. Its single and pair both fail at 91.60009765625 m return, 122.37405512653231 m vertical and 2.0501961516233838 days. The other 14 retain existing terrain context with unknown floor, vertical and days. Connected alternatives for 55/78 and 77/89 each have three stations. Rank 88 is separated by gaps and 84/86 meet at a corner only. See cross.json and sites.json.

## Reproduction

Use the project Python environment, local #477 OSM extract, access cache and ranking dependencies. Start with empty private scratch. The live services and free-space readings can change. The Madison script batches the follow-up and additional parcel comparisons together. Madison is excluded from the grid allow-list.

```sh
mkdir -p .west/r55
NODE_PATH=.west/node_modules node scripts/rank_mt55.cjs > .west/r55/ranks
.venv/bin/python scripts/snowrecon_rank_mt55.py boundary four ring heights extra extensions county
.venv/bin/python scripts/snowrecon_rank_mt55.py floors cross combined rank80
.venv/bin/python scripts/snowrecon_mt55_madison.py
.venv/bin/python scripts/snowrecon_rank_mt55.py context headers road publish
NODE_PATH=.west/node_modules node scripts/rank_mt55.cjs --verify
.venv/bin/python -m pytest -q tests/test_rank_mt55.py
NODE_PATH=.west/node_modules node tests/rank_mt55_browser.cjs
```

The land-screen and research index changes are reviewed separately from publish. The acquisition log in sources.json records the free-space checks and 343,433,121 bytes reserved against 2 GiB.
