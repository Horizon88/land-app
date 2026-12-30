# Western connected parcels

Open **Western US · connected parcels** in Plot Swipe. The existing Montana cards come first. The seven state folders contain new, independent results. No existing decision changes.

## Reading the evidence

- The unit in each report's 10 m counts is a connected layout. The site counts collapse layouts sharing a cadastral lot transitively within county, separately for new and previously reported land. Any overlap with a prior pass, discretion or R2 shadow lot marks a known variant. A previous failure can therefore be a new lead. No prior R2 verdict or floor substitutes for R0.
- Representatives prefer pass, steep review, discretion, near, then pending. Within a tier they prefer lidar evidence, fewer lots and more return vertical. Only actionable representatives appear on cards. New leads take priority over overlapping known variants. The handoff contains new confirmed leads only, with steep reviews labelled separately.
- Each compressed JSON ledger includes seed provenance, the original loss-audit windows, bounding boxes, lot adjacency, exclusions, exact public intersection measurements and every enumerated layout. Layout fields record the 10 m screen. Nested result fields record the final decision and the lidar source alongside it. A null role means the layout stopped before that measurement. Near and pending cases stay in the ledger. The plan lists every pending ID.
- A 0 m road distance means mapped contact with a TIGER road. Winter access, legal access, title, restrictions, easement coverage and sale status require separate investigation. The owner comparison is a normalized field match, not proof of title. Contiguity makes no common-ownership claim.

## Rebuild and limits

Use a fresh scratch directory via OBW_WORK and run `python scripts/snowrecon_owner_blocks_west.py` with the Montana builder dependencies, TIGER county and AIANNH archives in the shared cache. Network inputs can change. The script requires 5 GiB free and meters TNM and bounded 1 m COG reads at 2 GiB. The live privacy test uses the same scratch directory and OBW_LIVE=1. Only field metadata and Boolean comparisons persist. No names or name hashes.

The search starts from the 15 priority windows and published western seeds. It queries the full cadastral geometry intersecting the seed envelope expanded by 0.003 degrees, including every edge neighbour within the county adapter. The graph follows shared edges, excluding point contacts. It reaches up to four hops **inside that envelope**. This is a seeded search, not a statewide inventory or a cross-county title search. Connected layouts include a seed, with no acreage limit. Four and five lots are evaluated only if no one-to-three-lot solution works at 10 m. The upper role uses the mapped cat endpoint where available, the return role the longest part of the line and the road role the nearest whole parcel.

The search uses the unchanged #313 builder and local rule 4 on its branch. PAD-US non-private fee intersections must meet the builder's 5 m boundary-depth and edge conditions. Accepted strips are subtracted before routing. Wilderness and tribal intersections are excluded. Outside adapters with a private classification, private status is inferred from public-land exclusions and available cadastral evidence. Check classifications before acquisition. Alaska had no qualifying seed and AK-0 remains unvalidated.

10 m 3DEP gates use the seed's existing R0 fit, preferring explicit window fits. Missing fits remain unverified. The #302 route engine measures 1 m source data on a 3 m grid. The steep warning requires both paths to clear the sustained mask with all touched cells included. No TNM products is distinct from a non-COG, missing read or exhausted budget. Only the first allows retaining a 10 m pass. The regression is the Idaho singleton in #315 (90c0d7ae). All class, gate and route evidence is screening data.
