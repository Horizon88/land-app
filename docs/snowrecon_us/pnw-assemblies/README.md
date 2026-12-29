# Pacific Northwest snow evidence

Open `#snowrecon-pnw-assemblies` to inspect the diagnostic dossier. The v15 disk preflight returned 3,304,525,824 bytes free, below 5 GiB. This is the cached-data backup. No parcels were requested, no DEM was opened by the builder and no new assembly was evaluated or ranked. Existing Plot Swipe controls and plots are unchanged.

## Scope

The previous R0 sweep and recovery cover the qualifying ground identified so far. The v15 planner found no additional search window worth opening. The planner's regional probes appear in [plan.json](plan.json), with the original rounded values. Null indicates an unreported field. The Olympics count range covers 47.5–47.95° N and 124.2–123.1° W. Mount Baker west has a large standard error and the earlier sweep already covered Whatcom. [Eastern Oregon close-out](../east-or/closeout.json) explains the limitations in the eastern ranges. Assembly expansion remains open.

The dossier preserves all alternatives with a diagnostic pass in the [merged shadow file](../or-gaps/shadow.json). Its Washington summary counts 10 R1 rows in four distinct sites and 17 R2 rows in eleven sites. Eight alternatives pass both diagnostic rungs. The twelfth R2 site overall is Baker County 10S43E02300 in Oregon. Site groups merge transitive overlaps by county and parcel within each state and rung. Never sum the rungs.

All 20 combinations lack verified R0 floors. A null vertical is unknown. The builder replays the same station selection from cached observations and requires exact agreement with every recorded fit. R0 for Baker comes from the Eastern Oregon evidence ledger and its original card. R1 uses the same regional crest as the source analysis. R2 flags cooperative stations individually. No control or leave-one-out analysis is included.

## Resume

[Seeds](seeds.json) cover the five source decks and list exclusions. Two recovery records refer to individual connected pieces. Preserve the component in each source ID. Refetch only the original source fields, stay inside each seed cell and exclude public and tribal parcels before breadth-first expansion. Require at least 20 m of shared boundary and no more than five parcels. Retain prior pass IDs and apply the unchanged R0 gates.

The array estimate in the plan budgets two float32 grids and two byte masks for one cell plus a packed mask for each of the eight cells. It excludes runtime overhead, vector data and source tiles. Recheck the 5 GiB minimum and 2 GiB scratch limit before any expansion. The cached backup can be rebuilt with `python scripts/snowrecon_pnw_assemblies.py` from the repository root using the original snow observation cache. It never launches a parcel scan.
