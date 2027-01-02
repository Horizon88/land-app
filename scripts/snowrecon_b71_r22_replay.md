# Honshu 22 offline replay

The immutable parent is fff726727f5bd4a34c8f30257f301cc820bddb27.
The inventory is an observation of the allowed cache roots at run time.
Four matching archives had a published digest but no size. Their measured
sizes are separate. No archive download was attempted. The preservation
script is separate from replay.

## Bounds and inputs

This is a bounded offline sample because the full archive set is incomplete.
Use the lane 12 corrected graph and lane 15 projected remnants. The census
pins their compressed ledgers, private geometry caches and individual WKB.
The original MOJ, OSM and protection data are pinned in the lane 10 census
and lane 12 forest ledger. Retain the existing building, ski-area, public
land and private-control holds. No common control is assumed.

Intersect the four retained archive towns with lane 15 geometry (Otari,
Takayama, Minamiuonuma and Uonuma), plus Morioka, Nishikawa and Ajigasawa
from the cached ledger. In this sample, road coverage means a witness from
cached GSI experimental_rdcl passing public_rdcl. Missing keys are listed.
The distance to a known segment is an upper bound until the ring closes.
The lot-distance field in the census is null outside this witnessed corridor.

Within each town take 2–18 ha roots by descending area with some cached
native input and a road witness. Grow windows of up to 14 lots through
shared boundaries, prioritizing smaller road distances, then larger area.
Skip components below three members during window selection. Stop adding
windows at 28 lots. Enumerate all connected subsets of sizes 1–5 in the
combined window that touch the buffer. Outside edges are recorded. The
census commit precedes terrain trials. All sets fit the budget, so no
ranking cutoff is needed. None of this establishes results elsewhere.

## Replay order

Use the same local caches as lane 21 with SNOWRECON_SCRATCH, a lane22
subdirectory and SNOWRECON_DEM_CACHE. Run the snowrecon_b71_r22 scripts
in this order with the scripts directory on PYTHONPATH.

1. Use the committed census. The census builder is only for reconstructing
   the original snapshot with the same road keys. Ordinals refer to the
   corrected ledger in each town, never to raw parcel row numbers.
2. Run measure, returns, site, shrink and detail. These use only cached
   tiles. A missing pixel never receives a replacement elevation. The
   lowest snow sample is the lowest valid corridor lattice start. Check
   snow again on each actual qualifying base. The diagnostic distance in
   results is for the nearest valid lattice start, not the lift. Use the
   upper bound on each fit and the road proof in its vote instead.
3. The public-source receipts are frozen. Copy the sources array from the
   published product as JSON to the lane22 scratch file photos for replay.
   Do not repeat the requests. Run report then page. Page updates only this
   dossier, its registrations and its HTML. The six earlier cards keep
   their original registered links and photo records.
4. Run check_snowrecon_b71_r22.py and tests/test_snowrecon_b71_r22.cjs.
   The latter can decode the already verified photographs using the
   optional HONSHU_PHOTO_CACHE from lane 21.

Run 173 census at 0c31afb7 and its published head 0379841b have identical
census bytes. The intersection check uses every local union, selected lot,
context lot and inherited site and neighbour against that census.

Unresolved items are listed with the sources tried.
