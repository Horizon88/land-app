# Alaska closure and western ranks 337–398 · 31 December 2026

[Ranking replay](replay.json) · [R0 fits](fits.json) · [Exact layout results](outcomes.json) · [Getting there](travel.json) · [Follow-up lots](handoff.json)

No lead, tier, claim or score changes. Rank numbers refer to b9b95575. Of 30 ranked sites, 26 lack an R0 floor at the ranked point. Each of the four remaining sites has a separate contact ledger. The initial ledgers describe eligibility for measurement. The results file gives the final disposition of every connected set.

## Alaska

All ten [AKB centroids](../snowrecon_us_ak64/floors.json) and AK-MOA-5305019A4250780E stay AK-0 unverified. The same 37 eligible GHCN records reproduce the nine Southcentral grid fits, with no floor borrowed. Both Anchorage blocks and rank 350 have seven stations and r² 0.33872380773015465. Kenai has no 1 m DTM and Mat-Su lacks two controls. Terrain is context only. Reopen when a US-hosted runner can reach AWDB for the 51 matched SNTL stations. Actions billing remains an infrastructure dependency for the supervisor. No AWDB or Actions request was made.

## Exact sets and gaps

| Rank | Neighbour and block evidence | Terrain, steepness and remaining gap |
| --- | --- | --- |
| [338](338.json), [357](357.json) | Both Gallatin pairs split across two records. Each has five stations. | No R0 floor. No terrain comparison. |
| [370](370.json) | Nine lots including the two roots. Seven in the same block, one excluded for boundary review. | 19 measured options. The pair returns 144.5655517578125 m, short by 5.4344482421875 m. Adding 13127433101010000 reaches the [1941.053466796875 m forest corner](370-grid.json) and raises capacity from 3.687010126754396 to 5.600796572061759 days without increasing return. |
| [396](396.json) | Twelve lots including two roots. Three in the same block, one excluded for boundary review. | The ranked point qualifies. The actual pair and the eastern single fail the centroid fit at seven stations and r² 0.3415782766857998. The other single returns 153.5535888671875 m but has zero vertical above the floor. No forest high cell claimed on an unfloored lot. |
| [356](356.json) | Eighteen lots including the root. Eight in the same block, one excluded for boundary review. | All 17 measured sets return 145.732666015625 m, short by 4.267333984375 m. Every other gate passes. Discretion only. The single has 13.128517013041792 days. Building and high-value flags remain. [Both forest corners](356-grid.json) lie below the ranked floor. |
| [389](389.json) | Seventeen lots including five roots in three blocks. | 102 same-block sets pending lidar. [TNM](coverage389.json) returned no 1 m DEM and 37 Phase6 D24 point clouds. No same-project DEM or two independent controls. See the [project check](../snowrecon_us_rank_mt61/README.md). No QL2 or 0.5 m substitution. |

Rank 356 is the hop-two 230110017 in [#515](https://github.com/Horizon88/land-app/blob/bfab41ac/docs/snowrecon_us/ut63/RICH-UT-WEBER-230110005.json). The county identity and mailing comparison again differs from 230110005 + 230110010 + 230110030. The earlier three-lot figures never transfer. The handoff lists 16 discretionary alternatives with added lots for further checks, with identical return and no basis for promotion.

Montana DNRC and Utah UGRC supplied parcel geometry. The two MT-U pairs use both parcel prefixes in the original Montana feature labels, resolved by DNRC. Each ledger includes every direct contact with the ranked lots. Block numbers are local to a site. Each connected set includes a ranked lot. Corners alone cannot connect. Each lot is tested against each public source separately using depth and the diameter of the largest inscribed disk. Subtract narrow overlaps and retain wider ones with exact figures for review. Separate forest contact within 5 m from the highest measured private cell within 5 m. Four- and five-lot options are reserves. Refit at each clipped layout centroid before measurement.

[USGS grid checks](identity.json) compare a native pixel per tile, including both tiles of the Weber seam. Each grid log gives the source windows, missing cells, bounds and digest. The existing 3 m route analysis uses the 1 m mosaic. The results retain sustained steepness, both route checks, the 1 m D8 avalanche exposure above the return and every gate margin. A mapped road confers no right or winter service. Owner class is in the lot ledgers. Deed, exchange, easement restrictions, winter service and sale status remain unknown. Distances are in km from each exact private footprint. Existing cards also retain the global travel panel.

## Rule 10

No clearance. [OpenSkiMap](maps.json) operating polygons take priority over 25 m lift and run buffers. A miss cannot clear an operating boundary. [Montana](reference.json) compares normalized identities and complete mailing tuples against the three Yellowstone Club controls and 2,416 parcels intersecting 39 mapped polygons. The three matches outside the controls belong to adjoining lots in different blocks. Neither Gallatin pair matched the controls, the polygon reference or the 218 selected IRS records. Weber had no match among 77 county references. [Wasatch](349.json) and [Summit](365.json) have no qualifying snow fit, no mapped intersection and no resort subdivision term. Their ownership remains unchecked. Parent-company connections and official boundaries remain unresolved.

[Flags](flags.json) retain positive improvements or house indicators and total, building or density warnings. Density uses three times the local median with at least three positive comparisons. A missing baseline stays unknown unless an absolute threshold triggers. No personal fields were retained.

## Reproduction

Use the project Python environment with openpyxl, Chrome and Playwright. Set SG_WORK to fresh scratch and PYTHONPATH to scripts plus the data directories snowrecon_us_close66, snowrecon_us_ak64, snowrecon_us_sweetgrass_rule10 and snowrecon_us_mt_cadastral. Run from the repository root.

1. Run node scripts/rank66.cjs to verify the pin, then floors66.py. The snow station cache is offline.
2. Use foot64.fetch() for OpenSkiMap, then collect66.py, maps66.py, the MT cadastral areas.py, reference66.py and flags66.py. Only anonymous records leave memory.
3. Run layers66.py, ledger66.py, grid66.py, verify66.py and measure66.py with arguments 396, 370, 356 and travel separately. Run publish66.py. Keep the shared tiles intact. The [disk and byte log](run.json) sums acquisition and the separate reference replay, including retries.
4. Run pytest on test_close66.py, node tests/close66_controls.cjs and node tests/close66_browser.cjs. The browser check covers 30 ranks and ten closure cards at 390 and 1280 px.
