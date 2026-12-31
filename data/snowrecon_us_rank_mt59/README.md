# MT-O19 boundary alternatives and Montana ranks 133–170

**No whole-lot alternative clears.** The two retained lots are 13187103101010000 and 13187110101010000. Adding 13187103101020000 gives the best return with the fewest lots. It misses return by 4.7432861328125 m and snow-supported vertical by 66.84069444722627 m. Two misses fail. The original overlapping triple stays in boundary review. There is no replacement for due diligence.

## Whole-lot measurements

The original four USGS windows reproduce the exact #494 grid hash, with no missing cells. All eight layouts use the 1907.3879356581638 m R0 floor, 83.15930555277373 m above-floor vertical and 3.1020513046764457 days. The footprint of every layout reaches a mapped road. Base gap is the straight-line distance from the return endpoint to that network. Legal and winter access remain unknown.

A = 13187103101020000, B = 13187109101010000, C = 13187109101020000. C shares 1198.2326082016289 m with 13187110101010000. The ledger includes a second query covering the five-lot union. No whole-lot footprint has a private cell within 5 m of mapped national forest. The table gives the closest polygon distance instead. See layouts.json for exact lot sets, full route lines, gate margins, D8 exposure, access distances, contacts and per-source depth and width.

| Add to pair | Return m | Cat / descent clear | Over 35° % | Longest m | Exposure m² | Base gap m | Forest gap m |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| None | 112.1290283203125 | yes / yes | 10.753534504695905 | 110.30865786510147 | 289 | 15.91353661688556 | 12.401499796962234 |
| A | 145.2567138671875 | yes / yes | 10.424356446921914 | 110.30865786510147 | 815 | 323.2970335922723 | 12.401499796962234 |
| B | 112.251953125 | no / yes | 10.758348632692277 | 110.30865786510147 | 241 | 492.1837078004117 | 6.930405530745854 |
| C | 112.1290283203125 | yes / yes | 15.422980114259651 | 141.85281374238576 | 289 | 15.91353661688556 | 5.769667075779373 |
| A + B | 145.2567138671875 | yes / yes | 10.44772001937988 | 110.30865786510147 | 815 | 323.2970335922723 | 6.930405530745854 |
| A + C | 145.2567138671875 | yes / yes | 13.967773240990034 | 141.85281374238576 | 815 | 323.2970335922723 | 5.769667075779373 |
| B + C | 112.251953125 | yes / yes | 15.154656118146892 | 141.85281374238576 | 241 | 492.1837078004117 | 5.769667075779373 |
| A + B + C | 145.2567138671875 | yes / yes | 13.830178611890078 | 141.85281374238576 | 815 | 323.2970335922723 | 5.769667075779373 |

## Per-lot overlap depths (metres)

| Lot | PAD-US | BLM SMA | Montana | Decision |
| --- | ---: | ---: | ---: | --- |
| 13187102201010000 | 5.658343741315706 | 1.257872821373124 | 0.04742620275123727 | exclude |
| 13187103101010000 | 0 | 0 | 0 | within limit |
| 13187103101020000 | 0 | 0 | 0 | within limit |
| 13187109101010000 | 0 | 0.39939402897438325 | 0.08323621770516687 | within limit |
| 13187109101020000 | 0 | 0.8041990269159067 | 0 | within limit |
| 13187110101010000 | 0 | 0 | 0 | within limit |
| 13187111101020000 | 8.664041642143708 | 1.2674613816443778 | 0.011135640543340868 | exclude |
| 13187114101020000 | 13.880466925586724 | 14.948791284028681 | 0.13033368984596616 | exclude |
| 13187115101010000 | 7.014155498347245 | 2.1847287057165827 | 0.14487677363345217 | exclude |

The earlier combined public mask gave 0.08323621770516687 m on B. Splitting the layers attributes it to Montana. All three sources must independently meet the 5 m limit on both dimensions.

## Trimmed footprint (requires survey / lot-line adjustment)

Subtracting the PAD-US polygon removes 5516.06433155866 m² from 13187115101010000. Return is 172.4990234375 m, vertical 180.26880262308623 m and capacity 4.3236207547735805 days. The mapped forest corner is 2088.01611328125 m at 0.6246670865765199 m from forest. The strip is unnecessary for that return. The earlier #494 calculation already subtracted both PAD-US and Montana public land. Keeping the Montana-only sliver explains the small capacity difference from 4.323673283910792 days. This comparison cannot become a site, pass or claim.

## R0 triage

Fifteen of sixteen ranks have two to five stations. All six connected cross-site groups have four. Existing terrain is context only. No inferred capacity or vertical is supplied without a floor.

Rank 135, ASM-MT-A649EAA143C999F5, has seven stations and a 2135.109016233233 m floor. The pinned ranking and mt-assemblies-3 index identify **seven lots**. The previous five-lot lidar reference, ASM-MT-A3FF5DAC2B5B488B, had incomplete coverage. Neither its result nor the seven-lot coarse result transfers to any subset.

The ledger covers seven parents and fifteen neighbours. Eleven neighbours are eligible, two touch only at corners and two are other or unknown blocks. All 18 connected parcels screened negative against the #477 polygon and pick reference by exact normalized entity or complete mailing tuple in memory. Parcel 30147828101010000 has improvements and assessed value per acre at least three times the ledger median. No identity values were saved.

Both USGS native COGs opened. All 40,250,618 required cells in the buffered union lack elevation. Of 623 connected layouts containing at least one parent and at most five lots, 159 include the 5.504118790118412 m PAD-US overlap on 30137703101010000 and require boundary review. The remaining 464 are pending lidar. The missing data prevent route, forest-cell and exposure verdicts. No new lead or tier change.

## Reproduction

Use empty private scratch, local Montana OSM, station, road and access caches, and the pinned Git objects b9b95575 and 25fccc25. These scripts use live public sources. Disk readings and network reservations vary.

```sh
mkdir -p .west/r59
.venv/bin/python scripts/snowrecon_rank_mt59.py prepare grid sources measure
NODE_PATH=.west/node_modules node scripts/rank_mt59.cjs > .west/r59/ranks
.venv/bin/python scripts/snowrecon_rank_mt59.py floors cite blocks clusters neighbours surfaces flags
.venv/bin/python scripts/snowrecon_mt59_screen.py
.venv/bin/python scripts/snowrecon_rank_mt59.py assemble assembly_layouts native publish
NODE_PATH=.west/node_modules node scripts/rank_mt59.cjs --verify
.venv/bin/python -m pytest -q tests/test_rank_mt59.py
node tests/rank_mt59_madison.cjs
NODE_PATH=.west/node_modules node tests/rank_mt59_browser.cjs
```
