# Montana forest-edge alternatives · 30 December 2026

Open **Forest-edge layouts** on a parent in Plot Swipe. Decisions and pins belong to the original plot. The link inside the panel gives the full ledger, gate margins, mapped routes for the comparison and the reason for each exclusion. No new claim or published tier is created. A terrain assessment of `pass` is specific to that exact footprint. Alternative footprints still need an independent resort/club check and title, easement, sale, legal and winter access checks before use as leads.

## Reading the comparison

- The state cadastre supplied all intersecting parcels, including point contacts, around each complete original assembly. Names were normalized and compared in memory. A match is evidence only. The output retains the equality flag. The repeated all-nines non-parcel placeholder is counted once with a part count and excluded.
- Eligibility requires matching records and a private class. Exclude tribal and public land. For public overlaps record depth, area and EPSG:5070 bounds. Subtract strips no deeper than 5 m before routing. Set aside wider or uncertain conflicts for boundary review. Point contact alone cannot connect a route.
- Enumerate every connected set through five lots in this one-ring graph. Measure every contiguous one-to-three-lot polygon, the original layout, each single-lot extension of it through five, and larger sets containing the highest forest lot, a parent lot and the original designated road and return lots. The other four- and five-lot sets keep their geometry statistics and selection reason. Jefferson and Powell await the separate lidar lane.
- The high corner is the highest retained lidar grid centre within 5 m of the PAD-US USFS polygon. Each witness gives its coordinates, private boundary distance and nearest forest point in EPSG:5070. This identifies the upper lot. It does not assume a route starts at that pixel. Road, capacity, vertical and 15–25° return are measured on the union.
- The same R0 floor applies to each parent and its alternatives. USGS 1 m COG windows are bilinearly sampled on the shared #406 3 m analysis grid. The evaluator's R2 switch only requests a road trace. No alternative snow fit is used. Compare against the parent replay on this grid. The original published value is preserved separately, including Park 40F0 where the published 222.08 m return replays at 214.01 m.
- The route test counts touching sustained steep cells, including diagonal contacts. When needed, retry with those cells masked. Keep the original result as well. A clear cat route and return can earn steep terrain review, never an automatic pass for a sustained steep miss. A single eligible shortfall of at most 5 m stays discretion. Exact measurements and raw gate margins are in the ledger.
- Compare eligible sets containing the highest forest lot and at least one parent lot. Prefer one to three lots, a traced road link, no discretion or steep penalty, longer return, fewer lots, shorter road gap and higher capacity, in that order. A tie keeps the parent. A mapped 2025 TIGER road and an on-property link do not establish permission or winter maintenance.
- Easement percentages use the gross cadastral union. State conservation and PAD-US 4 easement coverage are separate fields. Their union counts each area once. The percentages say nothing about permitted uses. Each footprint includes seven WGS84 straight-line distances from the shared Getting-there build.

## Reproduction

Use the same public PAD-US, TIGER roads, county and access caches as the Montana edge and neighbour-evidence builders. Set `SNOW_NEIGHBOUR_WORK` to an empty private scratch directory and `SNOW_ACCESS` to the cached Getting-there sources. The cadastral and easement URLs, PAD archive checksum, independent #406 replay, disk observations and download meter are in `audit.json`. Each measured site's source record lists the USGS products and windows.

```sh
for stage in collect overlay plans distances acquire high measure expand parity publish
do
  python scripts/snowrecon_mt_fs_blocks.py "$stage" || exit 1
done
python -m pytest -q tests/test_mt_fs_blocks.py
node tests/mt_fs_blocks_browser.cjs
```

The meter includes retries. A shared-disk dip stopped the initial Madison read before a grid was saved. The retry used fresh windows after recovery. No shared tiles were removed.

## Results

Nine parent ledgers contain 105 adjoining records beyond the 24 original lots. Of these, 31 were eligible, 41 were public or unverified, 16 had point contact only, 12 did not match, four needed boundary review and one was a placeholder. Across original and adjoining lots, 33 narrow strips were subtracted.

Of 795 enumerated sets, 296 were measured, 492 were outside the four- and five-lot selection rule and seven await lidar. Within those 296 overlapping comparisons, 46 met terrain gates, 32 required steep terrain review and 218 failed. None qualified for discretion. These are layout counts, not distinct sites.

Three alternatives outranked their parent replay and are listed for diligence in `handoff.json`.

| Parent | Lots | Return (m) | Main change | Mapped easement union |
|---|---:|---:|---|---:|
| Gallatin 60E3 | 1 → 2 | 241.38 | Road gap 266.98 → 0 m, steep review | 0.39% |
| Park 13EA | 4 → 3 | 204.07 | Capacity 3.15 → 6.18 days, vertical above floor 370.87 → 391.26 m | 53.82% |
| Meagher 9E93 | 4 → 4 | 186.56 | Capacity 6.27 → 7.83 days, steep review, road gap still 966.99 m | 99.9996% |

Park E35F has a tied four-lot alternative with 75.15% mapped coverage versus 99.99% on the parent. Madison's fifth lot adds vertical but reduces capacity and leaves return unchanged. Neither changes the ranking. The other two measured parents remain their own best layout.
