# Montana · Meagher and ranks 411–480

[Exact comparisons](recovery.json) · [Ranks](ranking.json) · [Station fits and travel](sites.json) · [Gallatin operating checks](screen.json) · [Source and disk log](sources.json)

## Meagher

The [#525 ledger and route geometry](../snowrecon_us_rank_mt65/294.json) are keyed by exact lot sets. The fresh DNRC query must reproduce that ledger. Four of the 15 parcels are original lots, four are eligible neighbours, six are other or unknown blocks and 47169805101010000 has only corner contact. Its shared edge is 0 m. No gap bridging. [Prior resort checks](../snowrecon_us_rank_mt65/screen.json) cover all eight eligible lots. Official affiliations remain unresolved.

Before obtaining terrain, clip each lot by the union of state, PAD-US and SMA surfaces. Reject a depth or width over 5 m on any source. Fit R0 to the centroid of each connected private union independently. All 73 centroids differ. They select the same nine stations, so every floor is 2130.1652553944823 m. Applying the #391 parent floor of 2049.9575065819927 m would restore 80.20774881248963 m incorrectly.

Use the original four native USGS windows and require identical grid bounds and pixel hash. Compare each private 1 m maximum against the maximum of the four original lots. Separately find the highest private cell within 5 m of national forest. These raw elevations are distinct from the supported top used by the 3 m route analysis. Remeasure every connected layout containing a qualifying addition plus the original four and every five-lot extension. Keep all remaining exact measurements from #525 after checking the full fit. Each comparison includes both route outcomes, slope, exposure, capacity, travel and the original gate values. The full polylines remain under the same keys in #525.

**No same-owner vertical recovery.** None of the four neighbours rises above the existing 2273.654052734375 m summit. The only new forest-edge lot is 47169815101010000. Its high corner is 1926.6424560546875 m at 0.33424769391970405 m from forest. The 22 layouts containing it, the original four lots and the three other direct extensions give 26 reruns. The closest supported vertical remains 143.2016879648927 m. The shortfall is 6.7983120351073 m, outside discretion.

| Added parcel | Highest 1 m cell (m) | Below existing summit (m) |
|---|---:|---:|
| 47169815101010000 | 1953.635498046875 | 320.0185546875 |
| 47179933101010000 | 1852.0279541015625 | 421.6260986328125 |
| 47169808101010000 | 1809.7498779296875 | 463.9041748046875 |
| 47169804101010000 | 1761.83642578125 | 511.817626953125 |

## Other Montana ranks

All 12 station fits are below six stations. The historical returns are terrain context only. The 12 lots at 417 and eight at 479 describe original screening footprints only. No oversized layout entered a block search. No new terrain claims, promotions, scores or tier edits.

Earlier SWMT [107](../snowrecon_us_floor57/sites.json), [242](../snowrecon_us_rank_mt63/sites.json), [285](../snowrecon_us_rank_mt65/sites.json) and [398](https://github.com/Horizon88/land-app/blob/809eb26de86167d27d0d349158510741e77bd46d/data/snowrecon_us_close66/fits.json) have no parcel in common with the five current SWMT rows. The pinned ranking includes their lot sets and both W2 comparisons. [338](https://github.com/Horizon88/land-app/blob/809eb26de86167d27d0d349158510741e77bd46d/data/snowrecon_us_close66/338.json) and [357](https://github.com/Horizon88/land-app/blob/809eb26de86167d27d0d349158510741e77bd46d/data/snowrecon_us_close66/357.json) each had five stations, no floor and unresolved affiliations. None provides exact-set evidence for 473. The Gallatin check compares identity in memory with the Yellowstone Club picks and operating reference, plus selected IRS records and mapped ski features. Official boundaries and affiliations remain unknown.

Cite only [450](../../docs/snowrecon_us/fs-edge/mt-corners/FSE-19-MT-5C0A3CA49977601A.json), [463](../../docs/snowrecon_us/fs-edge/mt-corners/FSE-13-MT-40F05849CEF88824.json) and [471](../../docs/snowrecon_us/fs-edge/mt-corners/FSE-13-MT-E35FD609B5C6C5D3.json).

## Replay

With cached R0, road and operating reference inputs, the pinned Git objects and empty ignored scratch, run

```sh
mkdir -p .west/r67
node scripts/rank_mt67.cjs > .west/r67/ranks
python scripts/snowrecon_rank_mt67.py collect prepare grid measure floors screen publish
node scripts/rank_mt67.cjs --verify
python -m pytest -q tests/test_rank_mt{67,65,63,61,59}.py tests/test_snowrecon_sweetgrass.py tests/test_rule10_us34.py tests/test_exposure.py
node tests/rank_mt59_madison.cjs
node --test tests/test_snowrecon_land_status.js tests/test_rule10_us34.js
node tests/rank_mt67_browser.cjs
```

## Gallatin and run limits

Rank 473 has five stations and r² 0.23636241819043813. No parcel matched the cadastral reference or 218 selected IRS records. The nearest mapped ski feature is 21300.774474888185 m away. Parcel 06121122101010000 has an improvement flag and assessed value per acre at least three times the median among the three checked parcels. This is a relative flag only. Owner class, sale, winter road, deed and exchange limits, easements and corporate ties remain unknown.

The run reserved 1,305,481,774 bytes out of 2 GiB including retries. The minimum recorded free space was 14,651,486,208 bytes. The first grid attempt used an incorrect scratch path in the spawned reader. The final grid used the four original windows and matched the original SHA-256.
