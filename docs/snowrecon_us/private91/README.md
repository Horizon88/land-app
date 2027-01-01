# Idaho and Washington private returns · 1 January 2027

[Phone cards](index.html) · [Group counts and meter](summary.json) · [Source hashes](../retry90/unions.json) · [Native evidence](grids.json)

No new lead. Of 544 combinations, 15 went to USGS 1 m. Eleven had complete coverage and all eleven missed the 150 m return. Three Kootenai layouts reached 143.494384765625 m, short by 6.505615234375 m, with 403.61513397602926 m above the local floor. This reproduces the [earlier Kootenai result](../id73/index.json). King reached 139.5887451171875 m. Four Pierce layouts lack 2,635,190, 2,625,145, 2,559,431 and 2,563,249 cells respectively. The [South ledger](South-Cascades/layouts.json) links each count to its lot. No alternate elevation product was substituted. The previous Washington DNR 403 remains open.

## Partial search

The comparison assigns the starts of the [Idaho](../id74/corridors.geojson) and [Cascades](../gate74-cascades/corridors.geojson) lists to today's counties. Eight of those 80 starts fall outside these groups. Each new group has its own cap, so the difference cannot measure improvement.

| Group | Earlier starts | Private traces | Windows without cached elevation / total |
|---|---:|---:|---:|
| Panhandle | 10 | 40 | 0 / 135 |
| Clearwater | 15 | 40 | 122 / 219 |
| Salmon | 0 | unknown | Custer and Lemhi lack open parcel geometry |
| Sawtooth-Boise-Payette | 13 | 30 | 241 / 326 |
| North Cascades | 10 | 2 | 191 / 225 |
| Central Cascades | 17 | 40 | 57 / 279 |
| South Cascades | 7 | 40 | 48 / 316 |

A populated window can have gaps too. Each coverage.json gives valid cell counts, S3 rejects, cut counts and private footprint hashes. Missing data leave the region open. The Salmon hash refers only to the IDL diagnostic. Benewah, Shoshone and the 519 reserved Idaho M1 layouts remain outside this search.

## Reading the evidence

* The masks use #630 county hashes. The unchanged #624 private traversal uses EPSG:5070, 10 m cells, half-open 0.1° start tiles, neighbouring parcels and at least 1 km of elevation halo. Every selected line was checked inside its private polygon. A path can end near the finite window edge. The search retains the greatest drop per distinct bottom before S3. The nearest qualified station grid node supplies a provisional upper-terrain check only. The coarse screen uses the empirical p90 and ranks by the median. No bottom floor filter.
* Each contacts.json gives trace intersections, direct neighbours within 5 m, shared edge lengths, record equality, flags and independent public overlap measures. Two Adams traces and one Okanogan trace lack usable parcel keys. Seventeen adjacency lookups remain unresolved across Adams, Valley and Whatcom. Contacts beyond the first ring were checked for qualified extensions. The search covers connected subsets of the trace lots and their direct same-record edge neighbours, up to five lots. No inference from tax contacts or mailing similarities. Most Washington records support singles only.
* Each layouts.json records the participating traces and exact outside lengths where a connected private remainder exists. A layout needs a whole trace. Other traces touching that layout may only be partial. PAD-US fee, SMA, tribal and Idaho private-complement strips are removed independently per lot, with width and depth each limited to 5 m. Fragment areas and boundary holds remain visible. The only final snow fit uses the complete clipped footprint. One five-station near miss has r² 0.712589090654482. Prior references include related lot mentions and existing measured layouts. Bonner RP57N03W030001A uses its previous measurement.
* Native priority goes to one through three lots, then larger blocks, by greatest fully contained coarse drop, favouring more linked lots on ties. Overlapping footprints can share a read. Every decision uses its own footprint and checks native resolution and pixel identity. The ledgers include road gaps, cat and descent routes, steep share, longest steep segment, overhead exposure and seven travel distances in km. Steepness alone cannot erase a usable option. No M1 promotion, scores, tiers or new claims.
* Operating boundaries within 5 m and exact operator matches exclude. Run proximity alone keeps three Kittitas lots under operating land review. Records were compared in memory where available. No negative map result clears ownership, parent affiliations, subdivision status or mailing matches. Improved value flags possible buildings. High value starts at $1 million. Null means unknown. Deed and swap limits, easement terms, winter rights and availability remain unknown. Resolve these and operating ties before pursuit.

## Replay

Use an absolute fresh SNOW_NEIGHBOUR_WORK and the same shared public caches. Rebuild masks with the four acquisition and build commands in [#630](../retry90/README.md) using snowrecon_union90_idwa.py. Retain only scratch masks after verifying their county digests. The King ID lookup needed a longer GET retry. Live services and local DEM availability may change. Both modes of data/s2p90/calibrate90.py reproduced [the pinned control](../../../data/s2p90/control.json). The [native regression](../retry90/calibration.json) retains Sweet Grass at 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m vertical with steep review. Yellowstone Club stays last.

```sh
for region in Panhandle Clearwater Sawtooth-Boise-Payette 'North Cascades' 'Central Cascades' 'South Cascades'
do
  python scripts/snowrecon_private91.py scan "$region"
  python scripts/snowrecon_private91.py rank "$region"
done
python scripts/snowrecon_blocks91.py
python scripts/snowrecon_native91.py plan native measure
python scripts/snowrecon_report91.py
```

The run metered 1,529,551,911 bytes against 2 GiB. The acquisition guard samples df -h / and exact free bytes and stops below 6 GiB. Downloads paused during low space. Minimum admitted free space was 6,683,734,016 bytes.
