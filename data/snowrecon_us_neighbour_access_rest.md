# Four western sites and their adjoining lots

Each comparison keeps the original lots and R0 floor fixed. The table includes the original footprint in each layout count. No additional layout established a longer return, removed a steep review or demonstrated better public or plowed access.

| Site | Direct neighbours | Eligible | Layouts | Result |
|---|---:|---:|---:|---|
| Monte Cristo | 11 | 7 | 29 | All retain steep review. The comparison grid gives 173.411376953125 m of return and 1993.878452202381 m to the SR-39 priority segment. Its seasonal closure remains binding. |
| Ruby | 8 | 5 | 26 | All give 236.508544921875 m of return. Adding 7080117 cuts the mapped approach from 5075.527660572614 to 4456.65230037074 m. Neither public rights nor plowing are established. |
| Jefferson | 4 | 0 | 1 | All four public. No USGS 1 m product in the queried index. |
| Powell | 4 | 2 | 4 | Two same-owner neighbours. No USGS 1 m product in the queried index, so an improvement remains unverified. |

The layout ledger keys each comparison by the complete parcel set. It preserves the global disjoint reservation registry. Montana uses a transient comparison in memory. Utah and Nevada use contiguity only. The inventory records exclusion reasons, acreage and measured public overlaps. Utah private parcels retain only the land outside mapped fee overlaps of strip width. Ruby retains the two published seed shapes as the baseline. No extra Nevada parcel with uncertain public overlap is admitted.

The 1 m USGS products are sampled on the shared 3 m analysis grid, once across each complete comparison window. A different grid origin can change the original measurement slightly. Comparisons use the replay on that same grid. No UGRC lidar or changes to published tiers. The NOAA floor for Ruby is the #162 value of 2442.5921944246443 m.

Road approaches use the shared TIGER graph and UDOT priority matching. The Nevada network ends at a highway. A TIGER road cell does not establish public rights, a continuous private link to the winter approach or plowing. Four Ruby layouts lack an intersecting private road. Unknown service lengths remain null. PAD-US 4.0 easement union shares are zero throughout. Recorded rights, deed or exchange restrictions and sale status on additional land remain unknown.

Run scripts/snowrecon_neighbour_access_rest.py with the shared TIGER, PAD-US and pinned #322 travel caches and openpyxl installed. The report stores exact metrics, source windows, paths, distances in kilometres, and the lidar meter. The meter includes the preliminary Utah window and retries. Temporary files live in .west/rest. A failed lidar request remains pending with its host. Only an empty index establishes no coverage.
