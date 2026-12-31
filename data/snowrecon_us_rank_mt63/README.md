# MT-U09 and Montana ranks 211–260

**No qualifying layout.** MT-U09 alone returned 90.374267578125 m with zero snow-supported vertical. The shortest layout tying the best return combines 13187103101020000, 13187104101010000 and 13187110101010000. It has 3.10170969415174 days and a 145.2567138671875 m return, 4.7432861328125 m short. Its 83.15930555277373 m above the floor is 66.84069444722627 m short. The second miss rules out discretion. Adding 13187103101010000 ties both figures. All 58 measured sets failed.

Both mapped routes on the triple avoid the sustained steep cells. Slopes over 35° cover 9.1629% with a longest run of 110.30865786510147 m. The exposure check found 792 m² above the return, reaching 45.98777770996094°. The nearest road intersects the layout but is 323.2970335922723 m from the return base. On 13187110101010000 the BLM forest gap is 0.5202250799796998 m and the PAD-US gap is 12.401499796962234 m. The highest private cell within 5 m of forest is 1,623.0748291015625 m, below the R0 floor.

## A corner and two ways around it

MT-U09 (13187104101010000) belongs to the same recorded block as the two lower MT-O19 lots. The corner contact with 13187110101010000 has zero shared length and zero overlap. The gap to 13187103101010000 is 801.6199662638057 m. Two other lots in the block each supply a continuous path to 13187110101010000.

| Intervening lot | Edge with MT-U09 (m) | Edge with 13187110101010000 (m) |
|---|---:|---:|
| 13187103101020000 | 1539.5407087939693 | 801.6200138562516 |
| 13187109101020000 | 1613.5417097773648 | 1198.2326082016289 |

[The ledger](chain.json) covers all adjoining parcels of the three anchors. An in-memory Montana DNRC equality check selected one block. Shared edges and allowed overlaps connect lots. A corner or positive gap cannot. The 11 eligible polygons including anchors yield 109 connected sets containing MT-U09 with at most five lots. Each must pass the 5 m width and depth limits on PAD-US, Montana and BLM SMA separately. The 51 holds keep the offending lots and exact measurements. Clipping public land and checking connectivity again leaves 58 [exact layouts](layouts.json). The original MT-O19 triple remains survey-only.

## Measurement

Only MT-U09 qualified for R0. All measured sets use the same 1,907.3879356581638 m floor. The [original #489 evidence](https://github.com/Horizon88/land-app/blob/25fccc25e889b503e0a6417bb82faae57ff99324/data/snowrecon_us_rank_mt55/higher.json) includes ceiling checks on earlier combinations. Prior bounds are kept separately and apply only to those exact keys.

Four USGS 1 m windows reproduce the #489 grid. Western neighbours require more coverage. The analysis uses the original grid cells inside #489 and the same native sources on the same alignment outside it. The embedded rectangle must hash to the original SHA-256. A separate #494 replay supplies the eastern fringe where it extends beyond #489. Restoring #489 changed 327,505 cells versus the wider reprojected mosaic with the survey grid overlaid. No state DEM or coarse fallback. Each comparison includes road reach, return, mapped routes, sustained steepness, D8 exposure above the return and seven distances calculated from its private footprint. Both the cat route and descent must avoid sustained steep cells to allow steep terrain review.

## Resort and club checks

The [pinned screening method](https://github.com/Horizon88/land-app/tree/7d12026f7a91306067d5f041a2173b19adf1f2a1/data/snowrecon_us_club60) compares exact normalized entities or full mailing tuples in memory. The cadastral screen identified the three Yellowstone Club controls. None of the 11 candidate lots matched those operating references or the 218 selected Montana IRS EO records. None intersected an operating OpenSkiMap footprint. These checks cannot establish an official permit boundary, subdivision status or corporate affiliation. Those questions remain open. No lead, tier or claim changes.

## Remaining ranks

[Station counts, fit quality and exact prior sets](sites.json) come from the [pinned replay](ranking.json). Twenty rows have fewer than six stations. The Bitterroot pair has seven but r² 0.0118773554034416. Rank 250 has six but r² 0.3525256911659188. Both miss 0.4. All 22 stay unverified with snow-supported vertical and capacity unknown. Prior return is context only.

## Replay

Use the existing cached station, road, access and Montana control inputs. Fetch the two pinned Git objects above. Use fresh ignored scratch with the [disk and network guards](sources.json). The run reserved 1,554,607,331 bytes of 2 GiB and logged a minimum of 34.90 GiB free. Only anonymous matches and public measurements leave scratch.

```sh
mkdir -p .west/r63
node scripts/rank_mt63.cjs > .west/r63/ranks
python scripts/snowrecon_rank_mt63.py contacts floors triage land forest cad maps rule10 grid original measure publish
node scripts/rank_mt63.cjs --verify
python -m pytest -q tests/test_rank_mt63.py tests/test_rank_mt61.py tests/test_rank_mt59.py tests/test_snowrecon_sweetgrass.py tests/test_rule10_us34.py tests/test_exposure.py
node tests/rank_mt59_madison.cjs
node tests/rank_mt63_browser.cjs
```
