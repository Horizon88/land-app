# Montana forest edges

[Open Gallatin in Plot Swipe](../../../index.html?plot=FSE-12-MT-E0EBF246D0D6F66C#snowrecon-fs-edge). This search adds 22 distinct sites. Four pass with 1 m confirmation. Two are pending lidar because the USGS 1 m product index was empty. Five need steep terrain review, one qualifies for discretion, seven fall short on capacity, and three await usable lidar. No previous deck changes tier.

| County | Parcel IDs | Terrain evidence | Vertical above floor (m) | Return (m) |
| --- | --- | --- | ---: | ---: |
| Gallatin | 06060124101010000 + 06060124301010000 + 06060125101010000 | 1 m | 498.7953199411338 | 155.578857421875 |
| Park | 49025928301010000 + 49025928370100000 + 49025929201010000 + 49025930401010000 | 1 m | 370.8686221190628 | 204.08251953125 |
| Missoula | 04197735101020000 | 1 m | 274.5489972592802 | 168.9306640625 |
| Meagher | 47169803101010000 + 47169810101010000 + 47169811201010000 | 1 m | 223.40943677738233 | 183.85595703125 |
| Jefferson | 51120319101010000 | pending lidar (no 1 m coverage) | 303.82245801976524 | 236.06799522384517 |
| Powell | 28148610101010000 | pending lidar (no 1 m coverage) | 164.84250474041755 | 210.14889256569495 |

The Meagher pass is 354.21346069017704 m from a mapped road and has no verified private connection. A mapped road cell elsewhere does not establish legal access or winter service. The Madison discretion return measures 145.1939697265625 m, exactly 4.8060302734375 m short of 150 m. The five steep reviews have a mapped cat and return avoiding steep cells, with a penalty and a warning. They do not count as passes.

## Coverage

All 89 qualifying Clearwater grid windows were checked, including the 26 centered outside the state. The remaining windows comprise one Red Lodge, five Big Belt seam, 14 southwest Montana and 13 Garnet windows. Priority went to windows intersecting the six priority counties, then lower fit error. A separate Ravalli county query records parcels without applying a neighboring snow fit. All 3,005 appearances of 2,286 distinct Ravalli parcels stop at no_r0_floor.

The 50 m PAD-US 4.0 USFS fee-edge queries returned 28,948 parcel records across overlapping windows, with count parity in 111 batches. These represent 23,762 distinct IDs. 631 high-corner records represent 571 distinct IDs. The screen required at least 10 m of perimeter contact within the 10 m tolerance and a DEM maximum at least 150 m above the local floor. The shared builder followed matching records beyond cell edges. Of 390 block appearances, 56 extended beyond their initial window and none were clipped. The ledger records outside acreage and each narrow strip removed before terrain analysis. Name matching is evidence only and does not establish title.

The ledger contains 6,736 layout evaluations. 2,364 overlap earlier reports and carry a source pointer. The known-lot check includes published and reported plots and shared lidar claims. A raw ordering-only entry in the earlier Montana window inventory does not itself constitute a reported plot. Among new layouts, 4,132 failed. Overlapping alternatives collapse transitively by shared lot. Each displayed geometry retains its own measurements. The layout totals in report.json include alternatives and overlapping windows.

## Reproduction and limits

The Montana adapter imports the unmodified #346 builder at 290df74cd8cd85c142726c79f098d4b758f4072f. Run `python scripts/snowrecon_fs_edge_mt.py` with a fresh FSE_MT_WORK directory, the repository GIS dependencies, openpyxl and cached TIGER county and tribal boundaries. Only IDs, property class and geometry are used outside the in-memory comparison. Service data can change. The reported run processed completed windows in batches, then replayed the shared touched-cell rule against cached grids. Repeated lot sets reuse their COG window with the appropriate floor. The regression record for a rerouted cat retains the original #291 metrics for the checksum.

The lidar meter recorded 1,611,302,445 bytes against 2 GiB. No missing terrain was filled. The retry plan lists affected layouts and hosts. The USGS terrain uses the shared 3 m analysis grid for 1 m products. The separate travel table uses #322's pinned source files and WGS84 distances.

## Title and access review, 30 December 2026

Only the four lidar-confirmed passes have dated evidence in `diligence.json`. The other handoffs remain unknown. These are terrain passes. They do not establish a right to develop, acquire or access the property.

The ledger check reconciles every recorded adjoining parcel of the four blocks, including exclusions, against the same-owner graph. All 99 eligible connected one-to-three-lot layouts containing a high corner appear in the ledger. The Missoula card uses one lot, Gallatin and Meagher use three each. Park needed four because no smaller layout cleared the new-site screen. The DNRC record matched within each selected layout. Only the inferred category survives. A company suffix does not establish a particular corporate form.

The percentages measure the union of mapped easement intersections on the selected private footprint. PAD-US 4.0 uses its native equal-area projection. NCED-linked means the subset with a populated NCED identifier in that release. The live 4.1 service returned HTTP service error 429. Montana cadastral conservation easements and Montana Land Reliance (MLR) are independent overlays in local UTM. Do not add these percentages. A zero does not rule out recorded rights. Gallatin and Park both intersect two state features with deed references. Read the instruments before assuming that skiing, construction or transfer is permitted.

DNRC's exchange notice mentions Missoula County without tying the card to an exchange. The BLM active Lands and Realty search used county terms and a 30 km radius. Forest Service project lists were unavailable. Exchange history and deed conditions remain unknown. The winter distances include unverified TIGER approaches to a mapped MDT winter-service segment. No county plowing to a parcel was verified. The sale search deduplicated local US listing feeds by URL and matched parcel IDs or points within the footprint. Six Missoula cache overlaps came from Google map pins, including inferred multi-lot holdings. None was listing evidence. No active offer was verified.

Run `python scripts/snowrecon_fs_edge_mt_dd.py` from the repository root with an empty `.west/fsdd` directory and the Montana builder's caches. The generator compares registry strings only in memory. The terrain builder can reattach the dated packet by exact card and lot set without repeating the live queries.
