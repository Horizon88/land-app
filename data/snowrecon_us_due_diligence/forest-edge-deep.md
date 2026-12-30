# Forest-edge diligence · 30 December 2026

These three FSE files are evidence for the selected footprints. Terrain results, title and permission to use the roads are separate questions.

- **Missoula** has no PAD-US 4.0 easement within 1 km. The 22,342.9 m approach before published MDT winter service is unverified. A DNRC exchange notice mentions the county. The search could not tie that notice to this parcel.
- **Meagher** intersects a 2005 nonprofit-held easement by 2,052.47 m². PAD-US reports designation UNKE (unknown easement type). Check the instrument and the 353.1 m gap to the mapped road. The gap is already in the 5,384.8 m approach without verified service.
- **Monte Cristo** remains under steep terrain review. The road reaches Utah SR-39, which UDOT lists for seasonal closure. A short geometric match with a priority snow route cannot establish winter access. Verify the gate and the rights to cross all three private lots. Common ownership is unknown.

## Reading the evidence

Each site file has dated queries. The PAD-US layer uses the native equal-area CRS recorded in the source. Intersections use the union of easement polygons to prevent double counting. NCED stopped active updates in January 2025. The NCED link flag comes from PAD-US. No independent NCED terms were available. The layer can miss restrictions.

BLM GTLF and state centerlines showed no crossings. Forest Service road, trail, MVUM and SOPA requests failed. No public right of way can be inferred. The 10 km NEPA screen used active BLM Lands and Realty project points and exchange or acquisition titles. It found no matching points. Utah trust-land map queries cover the Dingell and Recreation exchanges only. Check the recorder and title history before relying on any restriction or access conclusion. The Montana recorder links could not be verified from this host. Public GIS cannot establish deed conditions.

Distances follow TIGER 2025 geometry. The total includes the initial gap and the matched portion of the winter route. The unverified length excludes that matched segment. Confirmed unplowed distance is unknown. The Montana paths come from #355. The Rich County path uses the same approach method on UDOT priorities 1–3. The OSM fallback for Montana checks tagged ways within 12 m of the path. The absence of matching tags gives no maintenance guarantee.

The sale screen checks USA listing points and exact parcel tokens in the local snapshot and published shards. A search without hits leaves availability unknown. The two views can overlap and their counts must not be added.

## Reproduction

Run `python scripts/snowrecon_dd_deep_3.py` with the pinned #353 commit available locally, the existing Montana PAD-US cache, and an absent `.west/deep` directory. The #355 base lacks the Utah shard. The app therefore carries the unchanged #353 Monte Cristo card and its travel indices as a fallback, keyed by plot ID. Live sources can change. No DEM is read. The run used about 41 MiB of scratch, below the 300 MiB limit, with over 18 GiB free at publication.
