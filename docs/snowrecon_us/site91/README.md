# Madison County and Montana private return search · v20.91

[Phone view](index.html) · [Full site judgement](../discretion-mt/FSE-19-recovery.md) · [Unsent packet](manual.md)

## FSE-19

The four northern additions, including 25069429101010000, add no upper terrain, return or cat route. The entire rise from 139.15 m to 206.02 m comes from moving the centroid and including station 365. The fit changes from 6 stations (2013.82 m, r² 0.759) to 7 stations (1946.95 m, r² 0.659). Only 25059905101010000 adds upper terrain, reaching 190.15 m on the six-station floor. There is no demonstrated physical capacity gain. Modeled capacity is 7.581376683723042 days for the clipped core and 7.672429730292515 for all four northern variants. Neighbour and road evidence is in [site.json](site.json) and [neighbours.json](neighbours.json). The field labelled gap to return base measures distance from the added lot to the existing base, separately from base-to-road distance. It does not imply an access right.

The [native replay](routes.json) reproduces #626 using four USGS products. The [subset screen](subsets.json) is limited to smaller combinations of those five layouts retaining the mapped descent lot. Its raw gate fields refer only to the subsets. The four-lot clipped replay is 139.1481540687364 m, 0.057861328125 m below the #618 comparison. The four-lot verdict remains unchanged. No sixth lot was appended.

DNRC identity and mailing comparisons were made in memory against Yellowstone Club controls and 903 complete operating reference tuples. The [indirect check](indirect.json) separates entity and mailing evidence. Agent and principal details are unknown. The same-day #626 winter polygon, county subdivision, COS and zoning findings are carried forward explicitly. No contact or registry request was made. The static MVUM connection timed out. County and state routes, sale sample and title sources remain linked in the dossier.

## Remaining gaps

2,775 of 2,787 Montana windows are accounted for. All twelve border cores include Montana land. The TNM index on 2027-01-01 supplied no replacement for n50w111. Both checks returned 404. The following remain pending_final.

- -93_247, -93_248, -92_247, -91_247, -90_247, -89_247
- -88_246, -88_247, -87_246, -87_247, -86_246, -86_247

[Ten incomplete attempts on nine sets](gaps.json) remain pending_lidar_final. The Phase 5 DEM remains the only native indexed project at these gaps. Phase 6 point clouds and state alternatives lack two validated controls. Missing native cell counts are 1,343,195, 496,108, 335,722, and 3,243,830 for each of seven attempts. The unresolved grids remain separate from the window inventory.

## Private search

The [union ledger](union.json) hashes the normalized little-endian clipped polygons per 12 km core in EPSG 5070. The manifest hashes sorted lines of window key, one space, polygon hash and newline. DNRC supplied 715,908 improved or vacant parcel objects at centimetre precision. Subtract PAD-US 4.0 non-private fee polygons and the BLM SMA public features before searching. The resulting area is 207,767.5379591428 km². This search geometry does not certify ownership. Final parcels are rechecked individually against PAD-US, SMA and the state layer. Every dimension must be at most 5 m. No owner data is attached to the union.

S2-P uses the shared extension at a8a61903. Run on the 1,703 previously full windows, including Ravalli. Reuse the #609 upper-terrain exclusions for 1,072 windows. A local C++ speed check allows even edges crossing holes, so its reachable drop is an optimistic bound only. It cannot supply a route. For each viable start, the maximum drop divided by the tangent of 15° bounds the descent's horizontal reach. The search retains that reach with four extra cells inside the 3 km halo. The original, unmasked DEM supplies the #567 S3 uphill flood. A qualifying grid fit is provisional. The shared private traversal verifies the actual covered edges and exact polygon digest. The 10 m screen keeps by p90 and ranks by median. Final fits use each layout's geometry.

Use the earlier #600 county groupings with the largest core share for boundary windows. Front includes Glacier. Ravalli stays separate. Other western cores use the west MT group, remaining eastern cores are retained as Other MT outside the seven requested shortlists. The earlier column counts retained records from #567, #600, #609 including residual, and #626. S2-P retains the highest ranked start per destination cell. The counts describe different searches. A proxy never confers eligibility.

[All endpoints](paths.jsonl.gz) · [Per-window results](regional.json) · [Ranked private corridors](queue.geojson) · [DNRC contacts](intersections.json) · [Final blocks](field.json)

Six groups contributed 40 corridors each, and Absaroka-Beartooth contributed all 14. Seven Other MT endpoints are retained separately. The Crazies control ranked eighth at 451.744140625 m on this 5070 grid. Cite first+north+west at 482.558837890625 m from the prior native replay. The separate matched-footprint calibration uses its own grid. No measurement or claim is replaced.

## Selection and replay

DNRC checks cover all 254 lines. A parcel with the bottom endpoint or at least half the route can seed a group. Each qualifying seed and its adjoining parcels were checked, extending two steps along connected same-entity edges. Point contacts alone cannot join lots. A grouped site uses one to three lots. Compare the private corridor rank, fraction contained by the layout, federal edge contact and lot count, in that order. The fraction tie-break is rounded to six decimal places. Preserve every alternative as evidence. Skip earlier exact measurements identified in the audit, review and claims indexes, land exclusions, disconnected layouts, missing or marginal fits and any public overlap over the per-source limit before selecting up to 15 distinct blocks. An entity or mailing similarity alone does not establish common ownership.

The 1 m check uses the #626 native identity and full gate pipeline. The 10 m graph and the measured footprint can have different boundaries. A route warning survives where both routes avoid sustained steep ground. Owner type and airport and town distances accompany the measurements. Remaining due diligence stays unknown. The review creates no claims, changes no tiers and does not promote a new site.

## Native results

The 181 anchors yielded 549 lots in 113 recorded groups and 1,053 layouts. There were 63 built-on and 36 high-value flags. The two categories can overlap. All 15 operating areas were checked after retrying Great Divide. Sixteen lots and 20 layouts were excluded. These checks cannot clear indirect control. The ledger retains 29 disconnected footprints and every per-source boundary dimension separately from the primary decision.

Of 15 blocks selected, 14 had complete native coverage. Lot 30128433101010000 remains pending because TNM indexed no native product. Two unrelated product reads returned RasterioIOError and three windows supplied no valid elevations. The window logs preserve those events. All 14 completed grids have zero missing required cells and zero nearest-cell identity differences. The Phase 5 index query for grid-38 succeeded on retry.

- Twelve layouts missed independent gates. The 222.078857421875 m return has only 1.2412414164723606 days of capacity. Road reach is 311.7394242645125 m beyond the limit for the 163.021240234375 m return. Lot 35368831101010000 is only 3.7088623046875 m short on return but has just 42.595189632910206 m supported and 0.26499430526184764 days.
- **Discretion with steep review** applies to 49052034401010000 + 49052035301010000. The return is 147.8497314453125 m, short by 2.1502685546875 m. The eight-station floor is 2225.7215514866934 m with 416.56799929455656 m supported and 3.122879940201276 days. The 8.149717567277696% steep share and 213.97770542341368 m sustained section warrant review. Both routes avoid sustained steep terrain. The exposure screen finds 6,789 m². The two lots form one recorded company group with neither built-on nor high-value flags. Control, official boundaries, deed, exchange, easement terms, access, winter service and sale remain unknown.
- **Steep terrain review** applies to Sweet Grass base+north+south. This exact comparison appeared in [the earlier closure](../sweetgrass/close.json) outside the initial claim lookup. The replay reproduces 482.558837890625 m return and 804.4054647218741 m supported. It substitutes 40111717101010000 for the benchmark's 40111707101010000. It adds no claim. Both routes avoid the 212.82337649086293 m sustained section. The steep share is 10.039325321330796% with 26,589 m² of exposure.

## Reproduction

Run from the repository root using the established Mac environment. The four scripts use only the lane's scratch under `.west/site91`. They depend on the Census, snow, terrain, road, operating-area and PAD-US caches used in #626. A live build requires current agency availability. The public ledgers and tests work offline.

```sh
python scripts/snowrecon_site91.py land neighbours routes subsets compare mvum gaps
python scripts/snowrecon_mt_private91.py inventory
python scripts/snowrecon_mt_private91.py cad
python scripts/snowrecon_mt_private91.py sma
python scripts/snowrecon_mt_private91.py union
python scripts/snowrecon_mt_private91.py getdem east n47w111 n46w110
python scripts/snowrecon_mt_private91.py getdem west n48w114 n48w115
python scripts/snowrecon_s2p91.py scan
python scripts/snowrecon_s2p91.py stage front n48w113 n49w114 n48w112 n49w112
python scripts/snowrecon_s2p91.py stage southwest n45w113 n45w114 n45w111 n45w110 n45w109
python scripts/snowrecon_s2p91.py fetch northern n47w116 n50w115 n50w116 n50w114 n50w113 n50w117 n50w112 n49w111 n49w110
python scripts/snowrecon_s2p91.py fetch belts n48w111 n47w110 n48w110 n46w109 n47w109 n48w109
python scripts/snowrecon_s2p91.py fetch residual n46w108 n45w108 n45w107 n46w107
python scripts/snowrecon_s2p91.py scan
python scripts/snowrecon_s2p91.py shortlist
python scripts/snowrecon_field91.py roots layouts jobs measure report stats
```

The initial field cache warmed during the scan. Final selection used the recomputed full shortlist. The [transfer log](disk.json) includes the preliminary work and interrupted request reservations. Treat the reported meter as reserved bytes. The eastern acquisition guard stopped two requests below 6 GiB. Shared free disk briefly reached 3.7 GiB under swap pressure. Acquisition resumed after cleanup and recovery. The western batch was trimmed in scratch once its interior windows completed. Shared tiles were kept.
