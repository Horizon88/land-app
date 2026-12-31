# Exposure follow-up and two same-owner comparisons

This is display evidence. It changes no published tier, gate, snow floor, resort decision or lidar claim. The exposure figures are not a hazard rating.

## Coverage

Computed parents increased from 57 to 128 of 132. Computed alternatives increased from 342 to 345 of 361. All 64 budget-pending parents and three budget-pending alternatives now have measurements. Seven additional parents matched existing inputs.

Benewah had 11 neighbours and 56 connected extensions. All replayed the same 149.014404296875 m return as the parent on the comparison grid. The original 149.01953125 m return is 0.98046875 m short and remains discretion only.

Powell had eight neighbours and three connected extensions. The measured pair and parent replay both returned 140.8438720703125 m. The published parent returned 140.8406982421875 m, short by 9.1593017578125 m. Two layouts containing 28148615201010000 are pending. Each lacks 933,724 cells on the 1 m grid and 103,744 on the 3 m grid including the 5 m buffer.

The baseline is #453 on main at 98923556. The finish packet records the before and after counts, source windows, controls, download reservations and free bytes. A run covers one mosaic. Layouts sharing lots use the same window in that run. A later run can revisit the same DEM product with a different window. A local tile is reusable with a matching SHA-256 sidecar. The native Powell and Jefferson members of Montana quadrangle 46112c5 were checked against #436's uncompressed pixel hashes.

The two additional owner-block layouts use the Idaho north and Wyoming/Washington/Utah lidar decks. For five Montana shadow rows the exact parcel sets and existing R0 floors match measured fits in the neighbour evidence. Their descents were replayed at those floors. R2 remains shadow only. No R0 floor exists for the Nevada parent or its 16 alternatives. Jefferson and two Washington parents still lack complete coverage. Their cards retain the missing cell counts.

## Layout method

Benewah County and Montana DNRC comparisons used normalized records in memory. Only a site key links matching lots. The ledger includes point contacts, which cannot connect a layout by themselves. As in #406 the search starts at the reported parent and enumerates its directly adjoining eligible extensions through five lots. It never transfers a measurement to another lot set.

The comparison uses the parent's existing floor, TIGER roads and the shared terrain and capacity routines. Cat and return checks include cells touched by the mapped lines. The best measured extension ranks reaching 150 m first, then both routes clear, at most three lots, higher return, fewer lots, higher vertical and more days. The original parent stays visible even when an extension adds steep terrain. A return below 150 m is never rounded up.

The common block windows differ from the original individual windows. Benewah uses the #405 products on the 1 m mosaic before bilinear resampling to 3 m. Powell uses the #436 native chips and the same 3 m mosaic routine with wider bounds. Compare each extension against its parent replay on the same grid. The original parent measurements remain authoritative. No missing heights are filled. The additional layout distances use the existing access inventory and footprint centers. These are comparisons only and carry no new lead or resort clearance.

## Reproduction

Use the pinned #411 objects required by #453, the local access and TIGER caches, and a fresh private scratch directory under .west/flow45. Run the finish script with prepare, parents, supplements and shadow in order. Run the blocks script with neighbours, benewah, native and compare. Then run the finish script with publish. The raw and intermediate rasters stay outside git. The three controls compare every replayed measurement to the #453 values before publication.
