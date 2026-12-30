# Montana land checks · 30 December 2026

The [index](index.json) covers 11 lidar-confirmed R0 cards, the separate Sweet Grass steep terrain review and five R2 shadow cards. Four R2 cards reuse the exact lot set of an R0 card. The fifth pairs a Meagher lot with a second lot. Card counts are not distinct-site counts. These checks change no eligibility, route, score or vote.

## Leads requiring title review

* [Sweet Grass](MT-4794AFC2C63919B1.json) has a 4,051.52 m² federal historic or cultural easement overlap on the original base in PAD-US 4.1. The Montana conservation layer and Montana Land Reliance show no intersection. These layers cover different interests. The geometry cannot establish whether the overlap is the reported reservation. Verify the exchange instruments, conservation terms and reservation survey before relying on a route.
* [Park assembly](ASM-MT-BC680900DA48F490.json) has a large overlap in all three datasets. One Montana Land Reliance feature covers 4,615,824.07 m² inside the assembly. Review the conservation instrument before assuming commercial use.
* [Park single](CW-MT-49025807301010000.json) has three PAD-US conservation overlaps. [Madison](CW-MT-25033610101010000.json) has small boundary intersections and no connected winter-service route in the tested network. Exact areas are retained, including sub-square-metre intersections.
* The two-lot [Meagher shadow](R2-MT-47169617101010000-47169617401010000.json) has two distinct cadastral records by normalized name. The Park and Sweet Grass combinations each group to one. Classes are keyword-based indications, not verified legal forms. PropType describes parcel use.

## Coverage and limits

The 30 km TIGER network search reuses the winter access studies by exact parcel set and routes the remainder against active MDT service. Distance includes the boundary gap and follows the approach to its first matched segment. Sixteen cards have partial service. Plowing to the site is unverified for every card. Snow_Plow_Routes is local to Kalispell. County catalog searches found no qualifying map in the six counties. Confirm the last mile with the road department.

NCED ceased updates in January 2025. The USGS download page now presents PAD-US 4.1. The historic 4.0 request remains open. The 4.1 query selects the Easement category, with HCAE for historic or cultural, CONE for conservation and UNKE for unknown type. Area is the UTM intersection with each feature independently. Never sum across overlapping records or datasets. BLM GTLF centerlines had no intersections. A centerline alone cannot prove a right of way.

The BLM NEPA search covered 34 active Montana/Dakotas Lands and Realty records. No exchange or acquisition title named the target county or had a project point within 30 km. DNRC exchange notices had no county match and land banking listed no scheduled auctions. Retry both forest SOPA lists, the Sweet Grass project record and the USFS road, trail and MVUM services. The aggregate status stays `not_checked` when coverage is incomplete. Each item date covers review of its sources, including reused network products.

No match was found by parcel ID or point location in the local listings file and current USA shards, or by positive area overlap with cached listing geometry. The 3,207 records screened include duplicates between sources. No live sale portal was searched. Sale availability remains unknown.

Run `python scripts/snowrecon_dd_mt.py` for a fresh build. Run `DD_MT_LIVE=1 python -m pytest tests/test_snowrecon_dd_mt.py` to repeat the in-memory privacy check. The index records disk bytes. The builder uses temporary files for public geometry and route evidence only.
