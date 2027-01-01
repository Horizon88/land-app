# Wyoming forest-edge review · 1 January 2027

**No layout reached lidar in this sample.** The #625 county unions dissolve parcel boundaries and the earlier statewide terrain windows were no longer present. The forest-corner script needs individual lots. We used the v20.99 backup, checking both ends of all 271 Wyoming S2-P paths from #638. This leaves unsampled forest edges open.

## What stopped the search

Of 301 connected layouts, 299 have at least one lot over 5 m on PAD-US fee or BLM Surface Management Agency geometry. The remaining two are both single lots.

- 41171510003300 has a mapped road gap of 0 m and a 237.3165283203125 m coarse return. Only five stations qualify (r² 0.9895205550133657). It also has building and high-value flags and lies 1211.133103812438 m from mapped operating terrain.
- 15780910001300 has a 206.706787109375 m coarse return and a 252.685567719405 m road gap. The best consecutive 25–45° upper rise among 36 shortlisted paths is 25.54541015625 m. The requirement is 50 m.

The largest block, anchored at 09510401916001, covers 102.04042340813841 km² across ten reachable parcels. Its anchor alone has a 232.877685546875 m coarse return and 0 m road gap. PAD-US overlap depth is 15.03068771489664 m and SMA depth is 15.030637533550456 m. All 27 combinations retain that hold. On 13831430001100 the PAD-US width is 1.7596426866041117 m but SMA width is 23.934301267707077 m. Both sources count.

## Reproduction and scope

Run from the repository root with the GIS environment, PYTHONPATH=scripts:data/gate76d, a fresh /tmp/sr99a, the #625 county unions in /tmp/sr90a and the existing shared SnowRecon caches. Run python scripts/snowrecon_wy99.py for the live public-source build. Offline checks use python -m pytest -q tests/test_wy99.py and node tests/wy99_browser.cjs.

1. Verify 23 hashes in unions.json. Link every endpoint to the 2026 Wyoming parcel service (endpoints.json). Of 42 lots within 5 m of USFS fee land, two were already excluded and six lack verified ownership. For 34 eligible records take the highest native 3DEP 1/3″ cell with center in the private footprint. Measure its full cell and center separately in EPSG:5070. Of these, 21 miss the edge and 13 meet 5 m on both sources. The same method finds Sweet Grass West at 0.9009776540697114 m by footprint and 6.044844921878252 m by center. No Montana layouts were generated.
2. corners.json gives every disposition. rings.json records adjacent lots, shared lengths, gaps and separate overlap widths and depths. Match the full recorded party tuple in memory. A mailing match alone or point contact cannot join lots. Area is the union of private geometry reachable within four shared edges from the anchor. Six blocks rank by m² times corner height above provisional floor. Six five-station blocks are unranked diagnostics. One four-station block stops at floor_triage. All twelve fit within the 30-block cap.
3. layouts.json retains 12 singles, 14 pairs, 43 triples, 93 fours and 139 fives. Search smaller combinations independently. Run S2-P a8a61903 and S3 0105f964 on each private footprint with the upper halo intact. Boundary-held shapes are diagnostic only. No snow mask or return-bottom cutoff. Of 301 layouts, 42 have shortlisted 15–25° returns and 15 also meet the upper test. paths.jsonl.gz stores layout key and paths in projected metres, including 25,818 shortlisted traces and 650 upper keeps across overlapping layouts. Own-site fits give 39 qualified floors and 262 five-station holds. No lidar score, vertical discretion, M1 promotion, dossier or packet. The Sweet Grass combination of upper terrain, gentle return and road reach remains unverified here. No steepness rejection.
4. checks.json covers 35 lots. All nine requested areas show operating in OpenSkiMap. Compare IRS Wyoming exempt categories and entity plus full mailing matches to operating parcels. Across 25 nearby mapped areas there were 139 parcel intersections with 93 complete comparison records. No match clears land by itself. 23 lots need operating-land review and 12 remain unresolved. Building flags use mapped footprints, high value uses assessed actual value at least $1 million. planning.json records county and town layer intersections. Missing layers, null codes and subdivision intersections leave resort status unknown. TIGER road distance does not establish legal or winter access. Title, exchange restrictions, easements and sale status are unknown. Travel distances are in km.
5. prior.json cites 260 lots across #549, #554, #568, #591, #595, #603, #615, #623, #638 and #647. No previously measured lot received another native measurement. The 18 earlier exclusions remain last on the cards. disk.json includes preliminary and final range reads, the paginated parcel retry and scratch removal. Total logged traffic was 209,354,095 bytes. Minimum free space before requests was 8,181,276,672 bytes.

## Earlier closures

Oregon Cascades 22 remain pending_lidar_final for controls or voids. California Warners remain floor_triage (0/202 windows with n ≥ 5). Steens, Alaska, Absaroka and Carbon unchanged.
