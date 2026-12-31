# Nevada and Montana native lidar follow-up

**258 of the 259 pending entries in #429 now have measurements.** The remaining entry is Jefferson. No change to published tiers, claims, resort screening or the shared gates. The work reuses previously enumerated layouts only.

| Parent | Entries | Outcome |
|---|---:|---|
| OBW-NV-40878908197ABB81 | 257 | 42 clear terrain gates, 58 fail, 157 boundary reviews |
| NV-ELKO-7070007-7080091 | 30 | 2 clear terrain gates, 11 fail, 17 boundary reviews. All 30 also appear above. |
| R2-NV-8090013 | 16 | No qualifying R0 floor |
| FSE-28-MT-BC5A753D7453A623 | 1 | Pending. Fourteen required cells missing at the native quad seam |
| FSE-32-MT-4143A39BE946148E | 1 | Fails return by 9.1593017578125 m |

These are 303 layout references and two Montana leads. Deduplicating the 30 exact repeats leaves 273 Nevada layouts and two Montana leads. No discretion results or new lead claims. [Results](results.json) maps each parent to its complete set of keys. Every repeated key has the same floor, lot set and measurement. For the 157 boundary reviews the raw terrain class is retained separately, including 51 that otherwise clear the terrain gates. Of those 157, 93 are also disconnected after removing public land.

## Elko County

The original pair 7070007 + 7080091 at the existing site has **505.5179129972307 m above floor**, 236.50830078125 m return, 4.450687203249549 days and a road gap of 0.9913809253025339 m. The longest steep run is 69 m. The modeled cat route and descent both touch zero cells above 35°. Higher steep ground lies within 100 m of the return. That is a terrain exposure screen only. It says nothing about avalanche conditions.

The two terrain-clear #430 alternatives add either 7080092 or 7080117. Both bring the road gap to 0 m without increasing vertical, return or capacity. Keep the two-lot comparison first. Neither common ownership nor legal winter road access is established. Existing diligence and Getting-there records stay on the parent cards. No transaction, title, club or resort clearance follows from this diagnostic.

Non-private PAD-US polygons are removed before routing. The widths on 7070007, 7080091 and 7080092 are 0.3959203899053185, 0.7427283072898225 and 0.17108692678150855 m. The 11.730204674247226 m overlap on 7080110 and 409.8250575685066 m overlap on 7080900 require review. Areas and projected bounds are in the overlap table. Road distance uses the clipped union and TIGER 2025 roads.

Both Nevada representations reproduce **2442.5921944246443 m** from six qualifying GHCN SNOTEL records within 60 km, r² 0.9413694911195739. For 8090013 there are six unique GHCN matches within 60 km but only four usable histories, r² 0.9243608616391497. USS0015j03S and USS0015j20S fail the shared snow-history requirement. No AWDB-only observations or shadow floors entered a decision. Station IDs, distances and years are recorded by parent.

## Terrain inputs

[Tile and source table](sources.json) records full native file sizes, archive offsets, hashes, nodata, transforms, CRS, source priorities, transfer meters and disk readings. Analysis uses the shared 3 m grid made from native data at 1 m or better. All results require the footprint plus 5 m. The mosaics start 150 m outside the union and the routes remain inside their layouts.

* Nevada includes both x62 and x63 across the seam. USFS R4 and East Central published COGs supply valid cells first. The two converted Upper Humboldt tiles supply the remaining 19 cells of the wider window. No separate published COG from the Upper Humboldt project was indexed here. Different projects are never treated as pixel controls.
* The 3DEP queries returned zero 1 m DEM products and 20 / 6 point-cloud records for Jefferson / Powell. The [Montana State Library](https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Quads/) provides native hydro-flattened elevation rasters at 0.9144 m nominal spacing. Each outer archive exceeds 2 GiB. Only complete DEM members were downloaded, with ZIP length and CRC checks. No statewide archive or point-cloud approximation was needed. Each of the six converted native rasters matched its uncompressed pixel hash and georeferencing. No separate same-project COG was available for the Montana rasters.
* Jefferson lot 51:51120319101010000 crosses the 45112h1 / 46112a1 boundary. After joining aligned native pixels before resampling, 14 of 335990 required cells still lack data. The exact indices are in the pending record. No hole filling or 10 m fallback.
* Powell lot 28:28148610101010000 uses both 46112c5 projects, with Powell first and Jefferson for missing coverage. Vertical is 173.0402841637083 m above floor, road gap 0 m, capacity 3.356190368594797 days, longest steep run 9 m. The 140.8406982421875 m return is below the 145 m discretion boundary. Both routes touch zero steep cells.

A mapped route counts all cells it touches. The 100 m exposure check looks for higher ground over 35° relative to the nearest return cell inside the analysis window. A negative result cannot establish safety.

## Replay

Use the existing geospatial environment, cached GHCN files and TIGER roads, plus the pinned #425 and #430 commits. The source stages use separate metered runs. If a guard stops work, resume in the same scratch directory. The Montana guard paused before a second tile until the verified Powell scratch rasters were removed. No shared tile was deleted.

```sh
export NV40_WORK="$(mktemp -d)"
git show 071690aa33323e965c52dae73ae310289f3aa0b9:scripts/snowrecon_lidar_complete.py > "$NV40_WORK/snowrecon_lidar_complete.py"
export PYTHONPATH="$NV40_WORK:scripts"
for stage in survey native montana measure publish; do
  python scripts/snowrecon_nv_mt_lidar_floor.py "$stage" || exit 1
done
python -m pytest -q tests/test_nv_mt_lidar_floor.py
node tests/lidar_ept_browser.cjs
```

## Jefferson point-cloud check · 2026-12-31

**Pending final verification.** All 14 seam centers have ground returns within one metre (1–11 per center). The [per-cell audit](jefferson.json) has 18 differences over 0.5 m in 5,860 paired samples, with maximum absolute difference 0.9710310000000391 m and median 0.06120827814152108 m. A second comparison at native pixel centers still had 9 differences over 0.5 m among 5,294 pairs, reaching 0.8171888125002624 m. No cells were filled. Consequently there is no new terrain, route, exposure or neighbour result. The #436 evidence, claims and tier are unchanged.

### Acquisition and controls

- The [USGS EPT index](https://usgs-lidar-public.s3.amazonaws.com/?list-type=2&prefix=MT_DNRC&delimiter=/) returned MT_DNRC_1_2018 only. Its [bounds](https://usgs-lidar-public.s3.amazonaws.com/MT_DNRC_1_2018/ept.json) do not cover Jefferson. Used the USGS TNM catalog request in [sources.json](sources.json) and the two intersecting original LAZ tiles in MT_DNRCphase1_6_2018 instead. Both USGS metadata records and [Montana terrain metadata](https://ftpgeoinfo.msl.mt.gov/Data/Spatial/MSDI/Elevation/Lidar/Projects/JEFFERSON_2018_JEcnty/Metadata.zip) report the 2018-09-25 to 2019-07-19 acquisition interval. Both input hashes and URLs are in the audit.
- PDAL retained class 2 only. Project horizontal coordinates to EPSG:32612 and convert the native international-foot heights to metres using 0.3048. Use the original 3 m grid centers from #436, each surrounded by a 21 by 21 grid at 1 m spacing, excluding the center for controls. One extra metre of point support is clipped around each grid. Use inverse squared distance weights within 1 m inclusive. Exact coincidences take precedence. Never extrapolate beyond the radius.
- Read only the two archived hydro-flattened DEM members, checking uncompressed lengths and CRCs against #436 before clipping in memory. For each offset compare the point estimate to the containing native pixel. Count paired samples by center, so overlapping rings can share samples. Report missing coverage separately. The second check re-evaluates at native pixel centers with full search-radius support within the crop. Approval requires all 14 centers supported and every paired absolute difference ≤0.5 m. No averaging across violations.

### Replay and resources

Use [the shared installation](../snowrecon_us_tooling.json). Set RULE10_WORK to a new scratch directory. Run `python scripts/snowrecon_jeff_lpc.py` successively with `points`, `native`, `control`, `publish`. The publish step handles a failed control only. For a successful control run the full #436 measurement and #453 exposure audit before any new classification.

Free space in KiB was 6,795,656 initially, 6,041,008 immediately before installation, 5,677,852 after, and 8,541,628 at close-out. Shared disk briefly fell below 5 GiB during the run (observed 4,148,240 KiB). The guard paused new reads. The interrupted north member was restarted from scratch and the second LAZ retried by range. No partial raster was used. The lane retained only small clips on disk and preserved the shared environment and tiles. Meters including retries recorded 1,190,515,417 native bytes, 183,539,049 point/setup bytes (including an 80 MB reserve), and 106,521,943 imagery bytes. Total 1,480,576,409 bytes. Even adding 256 MiB for package and metadata requests outside the meters remains below 2 GiB.
