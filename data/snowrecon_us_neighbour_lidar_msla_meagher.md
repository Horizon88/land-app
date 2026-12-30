# Montana road lots · 30 December 2026

Two existing sites have ten alternative layouts with shorter approaches to mapped winter service. None establishes a right to cross private roads, a plow schedule for the approach, sale availability or permission to operate. The original site tiers and access evidence are unchanged.

| Site | Direct neighbours | Same comparison group | Layouts including original | Shortest approach with fewest added lots |
|---|---:|---:|---:|---|
| [Missoula](../docs/index.html?plot=FSE-34-MT-F4D8C790F82CD27D#snowrecon-fs-edge) | 3 | 1 | 2 | Add 04197734101010000. The 22,342.88 m approach falls to 20,428.83 m. PAD-US shows no mapped easement. |
| [Meagher](../docs/index.html?plot=FSE-41-MT-33E4CA344DEABA02#snowrecon-fs-edge) | 8 | 4 | 11 | Add 47169809101010000. The 5,384.76 m approach falls to 3,169.05 m. The 2,052.47 m² easement still overlaps the site. |

Meagher lot 47169815101010000 alone adds no road benefit and leaves a 353.06778725566744 m boundary gap to the network. Five-lot combinations do not shorten the best four-lot route. None of the extensions increases the return vertical on a common grid.

## Reading the evidence

[Layout report](snowrecon_us_neighbour_lidar_msla_meagher.json) includes the queried Montana DNRC service, dated USGS product windows, TIGER county sources, Montana DOT winter service queries, PAD-US 4.0 easement overlaps and the NCED-linked subset. Every adjacent lot shares a positive-length boundary with an original lot. The comparison field is used only in memory. Acreage is geometry area in EPSG 5070 before exclusions for the inventory and after public strip removal for layouts.

Each site uses one shared 3 m grid from 1 m COGs. Reprojecting different window extents slightly changes interpolated heights. The original windows independently reproduce the published return verticals of 168.9306640625 m and 183.85595703125 m. The comparison windows yield 168.8018798828125 m and 183.8560791015625 m respectively, both before and after adding lots. Only within-window differences count.

The private route to the nearest road and the route to the start of the winter approach are tested separately. The latter connects the descent base to an interior cell within one grid diagonal of the entry. The final subcell gap is recorded and checked for private containment. Its grade is unresolved. The approach uses the same 30 km search envelope and road graph as the original diligence. Distance includes the boundary gap and road length to the first matched MDT winter segment. It excludes the on-site connector.

Run `python scripts/snowrecon_neighbour_lidar_msla_meagher.py` with the Montana forest-edge caches, then refresh the standard access and story inventories. The script checks the shared disjoint registry for unrelated claims and reserves each complete layout before reading lidar. As in #371, overlapping comparisons live in the report’s layout_claims ledger, keyed by the exact measured lot set. Only the linked alternatives appear as additional cards.
