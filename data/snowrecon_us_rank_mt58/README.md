# Montana survey handoff and R0 triage

**MT-O19 remains in boundary review.** The three recorded lots 13187103101010000 + 13187110101010000 + 13187115101010000 form one block. Montana cadastral comparisons ran in memory. The 15-row ledger covers all three parents and twelve neighbours. Six are connected in the same block, one meets only at a corner, and five are other or unknown blocks. None of the ten matched parcels raised an improvement or high-value flag (three times the median assessed value per acre across the ledger). Precise owner type, deed and exchange limits, easements, legal and winter access and sale status remain unknown. The triple had no cadastral resort match in #489. Recheck affiliation before any promotion, including the newly examined extension.

Public overlap depths on the high lot are 7.014155498347245 m in PAD-US, 2.1847287057165827 m in BLM SMA and 0.14487677363345217 m in Montana's public layer. The last two qualify individually. The overall result stays on survey hold because PAD-US exceeds 5 m. No governing source was selected. See alternate.json for widths, ledger, exact reserve keys, routes, exposures, grid identities and access distances. The handoff to UsaD explicitly disallows promotion.

## Terrain comparisons only

The three-lot evidence is the exact #489 measurement on its original grid. Return is 172.4990234375 m with 180.26880262308623 m snow-supported vertical and 4.323673283910792 days. Both routes avoid sustained steep cells. Terrain over 35° occupies 13.99843920511633%, the longest section measures 124.24264068711929 m and 183 m² above the return reaches 41.27516555786133°. All 40 unmeasured reserves in #489 have at least four lots. The other 47 exclusions have at most 83.32165906839873 m available above the floor.

The high lot has a 2088.01611328125 m cell 0.6246670865765199 m from mapped national forest. We checked the eligible ring on a wider grid aligned to the same 3 m lattice using the same four original USGS 1 m COGs. Both higher forest-edge additions preserve the 172.4990234375 m return. Both require steep terrain and survey review.

| Added parcel | Forest corner (m) | Forest distance (m) | Vertical (m) | Days |
| --- | ---: | ---: | ---: | ---: |
| 13187111101020000 | 2121.096435546875 | 4.330037830699406 | 214.22558973246123 | 7.115143223807734 |
| 13187114101020000 | 2103.2197265625 | 4.700522209996304 | 197.19800184183623 | 7.347139366360379 |

## Eleven Northwest ranks

All eleven have only three to five eligible stations within 60 km. No rank advanced to a mosaic or needed a pre-measurement resort comparison. Return and relief are existing terrain context only. Floor, supported vertical and capacity are unknown. The cross-site check includes related earlier #489 ranks. Rank 92 shares 1611.2817874756024 m with rank 78 but only a corner with rank 55. Rank 78 connects the triple. Both the pair and triple have three stations. No gap was bridged.

## Replay

Use an empty private scratch directory with the existing station, road and travel caches. The ranking source is pinned to b9b95575. Network-dependent source readings and disk logs can change.

```sh
mkdir -p .west/r58
NODE_PATH=.west/node_modules node scripts/rank_mt58.cjs > .west/r58/ranks
.venv/bin/python scripts/snowrecon_rank_mt58.py verify corners layers extend travel flags
.venv/bin/python scripts/snowrecon_rank_mt58.py floors clusters publish
NODE_PATH=.west/node_modules node scripts/rank_mt58.cjs --verify
.venv/bin/python -m pytest -q tests/test_rank_mt58.py tests/test_rank_mt55.py
NODE_PATH=.west/node_modules node tests/rank_mt58_browser.cjs
```
