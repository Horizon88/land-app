# Five-station geometry recovery

**No verified lead.** The Bannock pair A021-202 was the only extension with a qualifying snow fit. Its shared edge measures 833.515680 m. The sixth station moved from 60.386775 to 59.760805 km. Added terrain raised the estimated high by 15.318527 m and return by 27.928881 m. Even with that gain, the estimated high of 1,938.354518 m falls 148.997017 m below the 2,087.351535 m floor. The 226.506827 m coarse return cannot establish a qualifying start. No native 1 m measurement was warranted.

## What was recovered

The [prior audit](prior.json) checked #767 first. All 15 shortlisted layouts had native coverage. Thirteen had short returns. All 1,004 eligible stops on the other two had less than three days of capacity. No outstanding terrain-clear site remained.

The [observation ledger](observations.json) follows #759's missing-cache positions in population order, then its missing observations in file order. The P and A keys distinguish observations even when a source ID repeats. Station distances are in km. The sixth station appears at index 5. A hold remains binding regardless of a fit.

| Input | Outcome |
|---|---|
| 33 positions | 21 retained fits with five stations, three empty after public cuts, nine Wallowa or Baker positions excluded under the v21.20 boundary |
| 275 archives | Reproduced all 275 original five-station fits. On retained footprints 265 had five stations, eight had fewer and two reached six |
| 213 extensions | 207 had five stations, five had fewer and one had six |

The two qualifying single footprints lack comparable parcel keys. Their archived high cells are 189.475467 m below the Bonneville floor and 465.380538 m below the Oneida floor. Neither can advance. Public, unkeyed, duplicate and unverified records were retained for geometry evidence only. No WA, Lemhi, Custer, Gem, Clearwater, Cascades or v21.20 county parcel was requested.

## Evidence and interpretation

- The [fetch log](disk.json) covers 141,912,931 bytes, including public parcel and land layers and USGS 1/3 arc-second elevation ranges. There were no access denials. Only derived evidence remains.
- The 235 high cells use the [Idaho inventory](../se103/sources.json), original feature numbers, retained polygons, USGS windows and the same forest boundaries. Each matched height, center gap, cell gap, station list and fit. Six Teton layouts reproduced their station lists. Five Idaho County and one Elmore observation use the #675 county services and archived lot cuts, all within both tolerance limits. Their identity holds remain.
- For 28 Oregon observations we checked taxlot, archived area within 0.01 m², original corner and fit against the earlier private union. Umatilla feature numbers changed. Two observations share identical geometry and remain separate. The archive fit and current permitted footprint fit are separate fields.
- Boundary and Shoshone comparisons use #573's block ledger. Southeastern Idaho uses the #672 contact graph. Grant uses bounded county comparisons in memory. Snapshot matches do not establish current title. Public cuts are recorded [per lot](lots.json). A public intersection survives when both depth and width are at most 5 m. Larger cuts retain the remainder. P006 has only a fractional square metre remaining.
- [Layouts](layouts.json) includes 103 eligible bases and 213 positive-edge comparisons. Pairs and triples come first. Four- and five-lot comparisons test sensitivity. Each fit uses the centroid of the retained union in WGS84. No snow mask clips a lot. Each added lot must supply at least 10 m of estimated upper or return gain against the same layout without it. 178 comparisons lacked a demonstrated role. Five stations never qualify.
- The viewer uses simplified outlines or original reference points for excluded and empty positions. The [seven travel fields](travel.json) are straight-line km. No site advanced to due diligence. Operating affiliations, improvement and value flags, title restrictions, easements, winter access, sale status and avalanche exposure remain unresolved. No plot was reported or picked for a peak photo.

## Verification

Run the offline tests from the repository root with `PYTHONPATH=scripts .venv/bin/python -m pytest -q tests/test_recovery121.py` and `NODE_PATH=.west/node_modules node tests/recovery121_browser.cjs`.

For a fresh survey, use an isolated output copy and the existing shared caches. Run the recovery121 module functions acquire, layers, retain, grant and unverified in order. Run cells121.stage and recover, then blocks121.build. Stage the Oregon and union windows with stage(oregon=True) and stage(unions=True) before blocks121.evaluate. Run snowrecon_publish121.py and dossier_targets.mjs before recovery121.cleanup. The source services can change. Automatic workflows remain disabled.
