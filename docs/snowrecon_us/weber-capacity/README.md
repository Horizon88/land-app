# Utah capacity and boundary follow-up · 31 December 2026

No capacity-cleared Weber layout. The handoff is empty. The comparison changes no raw terrain tier, claim, score or R0 threshold. Plot Swipe and the research map exclude rank 57 under Rule 10. No site here is a new lead. Deed restrictions, easements, winter access and sale status remain unverified where prior evidence is absent. Road reach measures geometry only. Getting-there distances refer to each existing card.

## Weber

The search follows full UGRC polygons out to four adjoining steps for up to five lots. It compares county records in memory. Block numbers are local to each site. A match is evidence only. The 157 keyed parcels checked at rank 57 include remote parts of multipart records. A blank UGRC ID on the fourth search could not be compared. Layouts require one connected polygon after removing public land. The ledger retains all 11 disconnected rank 57 combinations, including the four- and five-lot options. No larger combination needed lidar.

| Rank and block | Connected lots | Capacity in days | Return in m | Cat / return steep hits |
|---|---|---:|---:|---|
| 14 · 1 | 230440009 | 2.841977749177906 | 398.128662109375 | 0 / 0 |
| 14 · 3 | 230440012 | 1.4938524625571568 | 147.1689453125 | 0 / 0 |
| 57 · 1 | 230120211 | 2.6617840011715383 | 157.697021484375 | 0 / 0 |
| 57 · 1 | 230120138 + 230120211 | 2.835919700203218 | 157.697021484375 | 0 / 0 |
| 57 · 2 | 231280034 | 1.5827221758221928 | 195.9443359375 | 0 / 0 |
| 57 · 2 | 231280034 + 231530001 | 1.610044960354268 | 195.9443359375 | 0 / 0 |

Rank 14 retains the #487 measurements at 2171.818154525809 m. The matching neighbour 230440007 conflicts with PAD-US across 16596.008838372843 m² to a depth of 19.445588694412244 m. Block 3 lacks an eligible matching addition. The three-block route remains excluded. At rank 57 neither block reaches three days at 2168.8102029448646 m. Both block 2 options also lack a connected road link. Capacity has no discretion band.

Both rank 57 blocks match the full county mailing field of 230440010, the development match from #481. Only the first also matches its recorded name. Treat as **not a lead: resort or club land** unless an unrelated shared agent or manager is verified. Shared mailing details do not establish common ownership.

## Iron

All 46 options are ownership_unverified. County ownership requests previously returned 403 and were not retried. UGRC supplied 15 adjoining IDs. Both D-1143 records lack LIR polygons and coincide over 1296842.6546265592 m², so each was tested independently using ordinary UGRC geometry. Neither combination uses both records. For the original two IDs, adding one always means three lots. Two-lot replacements were also tested against both members. Of 20 connected results, seven cite #473 by exact lot set. The other 13 use a fresh USGS 1 m mosaic. The 0.00830078125 m difference between the two near-miss values comes from separate runs and should not be interpreted as a measured improvement at that precision. No pair clears 150 m. Only the previous three-lot option reaches 159.043212890625 m.

## Other ranks

At Rich, PAD-US 4.0, BLM SMA and SITLA all exceed 5 m. The distinct depths and areas are in the site ledger. Verify against a survey before relying on any boundary. Each source was intersected separately in EPSG:5070. Only strips touching the boundary and at most 5 m deep can be subtracted without further review.

San Juan (102) has two stations. Sevier (120 and 125) has 12 and 13, Beaver (128) has six. All three of the latter fits fall below R² 0.4. None qualifies for a floor, so there was no lidar measurement there.

## Reproduction

Run `node scripts/snowrecon_weber_capacity.cjs` with b9b95575 available locally. Point SNOW_NEIGHBOUR_WORK to an empty scratch directory and run `python scripts/snowrecon_weber_capacity.py` with collect, terrain and publish in order. Use the existing SnowRecon environment. The ledger records the USGS windows, route traces, steep terrain, exposure above returns, exact citations and station evidence. The native products are 1 m only. The shared route evaluator uses a 3 m grid. The run log records reserved bytes including exploratory reads and sampled disk space.
