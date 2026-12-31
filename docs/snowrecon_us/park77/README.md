# Park and Ravalli evidence · 31 December 2026

[Phone cards](index.html) · [Park handoff](handoff.json) · [Ravalli layouts and neighbours](report.json) · [Unsent draft](../../snowrecon_records_requests/park_roads.md)

## Park County

The two-lot footprint matches FSE-13 in #428 and the exact lidar layout in #568. The earlier 214.0130615234375 m return used a different floor. The current 222.078857421875 m return uses 2099.119466321784 m. Both the cat route and the descent avoid sustained steep terrain. The 201 m steep section still warrants review. Exposure above the return covers 16,589 m².

The cadastral identity check covered 39 operating polygons and the Yellowstone Club controls. The IRS extract had 12,453 rows. No match, subdivision or survey flag was found. OpenSkiMap distance cannot clear affiliation. An official boundary or Edmund’s mapped-distance confirmation remains necessary.

The mineral layer describes subsurface coverage. It cannot establish deed conditions. Both patent lookups remain unresolved. MLRS acquisition and historical sale layers and USFS exchange polygons recorded zero intersections. The Park recorder’s public page does not establish terms. The #432 label is none mapped. Only the highway end of the 3,046.2549624722733 m approach has verified plowing. The 12 crossing records retain unknown rights and service. Empty lot lists indicate an unidentified parcel. The #428 sale-source check dated 30 December found no listing within 250 m and leaves sale status unknown. No inquiry was sent.

## Named-feature search

The [USGS GNIS download page](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data) links to the Montana domestic names extract. The four matching rows retain published strings, including stream source coordinates. Each 10 km radius uses the primary point and the Montana terminal cell in EPSG 5070. Search windows have 12 km cores and 3 km halos. The mask guides scheduling only. S2 retains the calibrated p90 opportunities and ranks by median. The provisional floor applies to upper terrain. Overlapping searches share one corridor ID.

Of 2,260 distinct corridors, 2,175 fall entirely on PAD-US public land. DNRC returned 80 private intersections among the remaining 85 corridors. Even short private intersections entered the block search. Two lots match three BR records in [#575](../ravalli75/report.json) and are cited there without new measurement. Neither MT-2 nor MT-10 had a direct hit. MT-10 remains R2 shadow — not adopted — not a pass.

The 551 directed neighbour checks cover 81 lots. Matching used transient cadastral identities, shared boundaries and connected overlaps. Each new layout contains one to three adjoining lots from one block. All lots must satisfy the 5 m overlap rule on PAD-US, the BLM Western US SMA polygon copy and Montana’s state layer. At least one lot must reach Bitterroot National Forest within 5 m on both forest maps. A null SMA distance means no forest polygon in the expanded query window. These lots also miss on PAD-US. The original failed BLM host was never retried.

All 103 layouts retain their own clipped footprint fit and seven travel distances. The 58 overlap holds, 36 forest contact holds and one disconnected footprint retain their individual evidence. Each of the eight remaining layouts used the 2019 Ravalli USGS product. All 2,892,762 comparisons matched native 1 m pixels. Five terrain-only comparisons have unknown floor and capacity. The best qualified pair falls 112.6185302734375 m short of the return threshold. No pass, claim, tier or scoring change follows.

## Reproduction

Use the shared DEM, airport, places, station, OSM and PAD-US caches. From the repository root run the following in the project Python environment.

```sh
mkdir -p .west/park77
clang++ -O3 -std=c++17 -shared -fPIC scripts/snowrecon_gate74.cpp -o .west/park77/scan.so
python scripts/snowrecon_park77.py zero park handoff
python scripts/snowrecon_park77.py gazetteer terrain corridors roots pad layers classify travel
python scripts/snowrecon_park77.py catalog lidar
python scripts/snowrecon_park77.py resort
python scripts/snowrecon_park77.py publish
```

The evidence directory at `data/snowrecon_us_park77` holds the GNIS rows and ZIP digest, individual corridor dispositions, prior gap and Wyoming fallback, disk samples, combined transfer meter and shared module blob at 4b4a85e5. The Powell query covered the entire missing grid and returned only the original #575 product. Its 167,996 missing cells remain pending. The Wyoming cadastral screen and zero PAD-US public overlap support a private classification without establishing title.
