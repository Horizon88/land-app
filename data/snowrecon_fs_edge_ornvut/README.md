# Forest edge search in Utah, Oregon and Nevada

[Open the Rich County layout in Plot Swipe](../../docs/index.html?plot=FSE-MonteCristo-UT-17B604A7DF525E36#snowrecon-fs-edge).

The three new review cards are Utah contiguity candidates. The private class is a source classification. Common ownership, title, development rights, land exchanges, easements, winter road maintenance and current availability are unverified.

| State | Qualified windows | USFS edge km | Parcel records | High corners | Resolved blocks | Layouts routed or screened | New review cards |
|---|---:|---:|---:|---:|---:|---:|---:|
| UT | 15 | 1629.16 | 4603 | 331 | 93 | 1029 | 3 |
| OR | 50 | 7631.43 | 15468 | 3 | 2 | 9 | 0 |
| NV | 26 | 2553.60 | 8530 | 12 | 7 | 26 | 0 |

Records can repeat between windows. Counts in report.json split each window by county adapter. Nine additional Utah windows lack a qualifying snow fit. Twenty Utah parcel keys had multiple records and could not establish a unique footprint. The compressed ledgers retain every occurrence. Nine Utah blocks extended past a window edge. Their full footprints were kept and outside acres recorded. There is no parcel area cap.

The Rich County return measures 172.947509765625 m on 1 m lidar resampled to the shared 3 m analysis grid. The sustained steep section requires review. The mapped cat route and descent both avoid it, earning a 20-point penalty under the shared rule. The two other cards missed the three-day private capacity threshold on the initial surface. Neither is a pass. Oregon layouts failed on return, road or vertical. Nevada layouts failed on vertical or road.

## Method and limitations

The shared engine is pinned to UsaB's 290df74c. The adapters use the Utah, Rich and southern plateaus window centres, the PNW Oregon fits, Nevada fits plus #288's three additional cells and the #173 Sierra fit for the three Carson windows. The Utah sources are the counties specified by the original windows. The adjoining-lot search follows the source layer beyond the window, without joining different county services across a county line.

PAD-US 4.0 USFS fee boundaries are dissolved before clipping. Each 50 m query checks count against distinct object IDs, then checks page sizes. Union County required an explicit 50 m polygon in WGS84. County layers follow #332's field table. Douglas uses the Oregon gap adapter's TAXID only. Utah requires private OWN_TYPE. Nevada has no owner field. The Oregon high corners were in Baker and Linn, both contiguity only. Non-private fee and tribal footprints are excluded. Narrow strips require private classification and are subtracted before terrain measurement. An early exclusion can leave maximum elevation null.

Candidates require at least 10 m of frontage within the 10 m tolerance and a measured maximum at least 150 m above R0. The search queries every adjoining lot of the corner and expands up to four links for a five-lot site. It enumerates connected subsets, ranking road reach, above-floor vertical and gentler terrain. The best option per corner and size goes to the shared route screen, one through three lots first. Larger layouts are tried when the block has no qualifying smaller layout, including after lidar. The ledger separates enumerated counts from measured layouts. This shortlist can miss a viable alternative. A zero yield does not rule out other sites.

The existing-deck and claims exclusions precede lidar. Eighteen layouts were measured in six COG windows, including two whose preliminary 10 m steep verdict was subsequently tightened by the final upstream route check. Seventeen missed the return cutoff on lidar. Four disjoint claims reserve exact measured footprints. The plan indexes all 18 measured layouts and identifies unmeasured combinations of those lots as pending with their 10 m screen reason. A result applies only to the exact lot set. The meter recorded 289185413 bytes against 2 GiB. Disk started at about 22 GiB free and remained above the 5 GiB guard.

## Replay

Use the SnowRecon Python environment with openpyxl, NOAA/GHCN caches, TIGER 2025 counties and AIANNH, and the state PAD-US 4.0 geodatabases. Place the Utah archive from snowrecon_dd_west.PAD_URLS in .west/edge/UT.zip. The Oregon and Nevada archives use the wa-west and truckee caches. The comparison revisions listed in report.json must be available to git. Use an empty .west/edge directory dedicated to this lane.

For each state in order ut, or, nv run the following commands, replacing STATE with the lowercase code.

```sh
python scripts/snowrecon_fs_edge_ornvut.py STATE prep run screen ground heights
python scripts/snowrecon_fs_edge_ornvut.py STATE rings
python scripts/snowrecon_fs_edge_ornvut.py STATE ground
python scripts/snowrecon_fs_edge_ornvut.py STATE routes
```

Then run the measurement and publication stages. Live services and the final upstream steep-route check can change the number of lidar reads on fresh runs.

```sh
python scripts/snowrecon_fs_edge_west_report.py known lidar process
python scripts/snowrecon_fs_edge_ornvut.py ut expand
python scripts/snowrecon_fs_edge_west_report.py known lidar process publish
node scripts/research_inventory.cjs --tabs
python -m pytest -q tests/test_fs_edge_ornvut.py tests/test_fs_edge_corners.py
node tests/fs_edge_corners_browser.cjs
```
