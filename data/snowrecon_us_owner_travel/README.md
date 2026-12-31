# Layout comparisons and travel audit

Run `python scripts/snowrecon_owner_travel.py` from the repository root with the
two pinned revisions in local Git history and the verified #322 source cache.
The scope is fixed to #411 at cfb42d46 and #416 at dd66b13c. No terrain,
resort, sale, access rights or deed decision is made here. The eight layouts
in [handoff.json](handoff.json) link to nine existing cards. Two Park variants
share the same three-lot alternative. Review access, deed terms and sale
against the listed lots. Resort screening remains open even on added lots.

## Owner evidence

On 2026-12-30 the generator matched 53 Montana DNRC parcel records, four in
Bonner, three in Boundary, five in Shoshone and four in Utah UGRC. The
source keys in the companion JSON resolve through the layer URLs in
`snowrecon_owner_blocks_west.py` and DNRC in `snowrecon_dd_mt.py`.
The query and geometry requests are separate. The latter asks only for
parcel IDs and geometry. No raw response is saved.

Counts are distinct recorded primary-owner strings after case and whitespace
normalization. One block means every lot had the same normalized entry.
This is a screening proxy. Joint interests, related companies, spelling
variants and beneficial ownership require independent verification.
Only class, count and agreement flags survive the comparison.
Five class results were inconclusive. The two Utah layouts expose only a
general category, so both count and class remain unknown there. An
unclassified record is never presumed to be an individual.

## Getting there

[Audit](audit.json) uses #322's polygon centroid and nearest-destination
method. Distances are straight-line kilometres. All 15 existing sites and
eight layout results matched their respective site and neighbour ledgers.
Sweet Grass was audited for travel only. Seven layouts differ from the
parent centroid. Shoshone remeasures the same three lots. Its centre return
is 149.9532470703125 m, 0.0467529296875 m below 150 m, discretion only.

The build started with 7,579,369,472 bytes free and ended with 7,578,013,696.
Each parcel request checks the 5 GiB guard. At most 12 responses of 4 MiB
are read. No DEM tiles are requested. The companion data do not write to
lead decks, claims, due-diligence records or tier tables.
