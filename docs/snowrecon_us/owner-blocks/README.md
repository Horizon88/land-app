# Montana connected parcels

[Open Plot Swipe](../../index.html#snowrecon-owner-blocks) · [Layout cards](layouts.json) · [Lot decisions and earlier steep-only replays](../../../data/snowrecon_us_owner_blocks.json)

The 11 confirmed Montana R0 sites and two within discretion in the MT/WY lidar audit lead to eight matching-name components. The search follows shared edges beyond the original boxes without an area limit. It compares normalized recorded names in memory. A match is evidence only. Title, availability, winter access and avalanche safety are unknown.

Of 291 distinct private candidates in the components and seed comparison rings, seven require boundary review, 62 occur in shortlisted combinations and 222 have ordering measurements only. The shortlist tests adjoining lots, high corners, approach and return combinations, and alternatives within each block. It is not an exhaustive lidar search. Whole layouts use up to five lots. The 10 m grid orders options only. R0 uses the MT/WY audit's 1 m lidar on a 3 m analysis grid. Rankings favor matching names, gate status, fewer parcels, vertical above the floor, 25–35° acreage and forest proximity. Exposure at or above 35° is separate.

|Recorded names|Pass|Discretion|Steep terrain review|Fail|Withheld for boundary review|
|---|---:|---:|---:|---:|---:|
|Matching or single|44|5|14|9|2|
|Different|8|0|1|0|1|

The 52 passing layouts form seven groups when linked transitively by shared parcel. They include previously known land. Two of the five discretion layouts also carry steep terrain review warnings. Their returns fall 1.363525390625 m and 0.057861328125 m short of 150 m. Both mapped routes avoid sustained steep cells. The other 15 steep reviews miss only the sustained steep gate and have mapped ascent and return paths clear of sustained steep cells. In a separate replay of six earlier steep-only rejections, ASM-MT-19A4A1DD6433B498 in Park County cleared R0 on lidar. The other five missed the intermediate return. Original rankings remain unchanged.

For private cadastral candidates, subtract every public strip. A boundary-connected intrusion up to 5 m deep qualifies for clipping even when its area exceeds 5 m². Wider or internal conflicts require review. The lot audit records projected bounds, area and maximum inward depth in UTM 12N. Public and tribal exclusions still apply.

## South Crazy Mountains

The five original sections each exceeded the old assembly size limit. The north centroid lay beyond 45.945° N. Both west and east failed the old PAD-US area test before road screening. West alone is over 2 km from a road. With section 8 as the sole starting lot, the high-corner search recovers north and west together. The combined layout has a 212.82 m sustained steep run, so it remains in steep terrain review.

The [shared Sweet Grass analysis](https://github.com/Horizon88/land-app/blob/e76654841ce4707f58880756a7c1979112774ab2/docs/snowrecon_us/sweetgrass/README.md) reports a January 2022 exchange and a commercial development restriction on the base except for one recreation cabin. Verify the recorded easement and 1.03-acre reservation before relying on this land. The state easement and Montana Land Reliance maps are incomplete. The East Crazy federal exchange polygons indicate spatial overlap only. A zero on any layer does not establish unrestricted use.

## Reproduction

Run python scripts/snowrecon_owner_blocks.py with the original Montana source caches, snow observations, TIGER layers and pinned Sweet Grass commit available. Use empty scratch at /tmp/ownC30. Live DNRC and public layers can change. The generator requests only parcel ID and the transient comparison field from cadastral features. It retains no names or name hashes. It reuses the five-section measurements only where the clipped mask and routes still agree. Lidar windows may be batched differently on rebuild.

Run python scripts/check_owner_blocks.py, python -m pytest tests/test_owner_blocks.py and node tests/owner_blocks_browser.cjs to check the publication, raw-section regression, mapped routes, mobile layout and saved decisions.
