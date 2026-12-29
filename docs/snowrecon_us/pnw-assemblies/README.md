# Pacific Northwest assemblies

[Open Plot Swipe](../../index.html#snowrecon-pnw-assemblies) for four passing combinations at two distinct Washington sites and one discretion combination. Keep, Pass and comment pins use the existing plot ID storage. The [diagnostic dossier](index.html?evidence=1) is linked from each card.

## Search and counting

The [seeds](seeds.json) cover five source decks. All 12 eligible R0 seeds were expanded across eight original query cells using WA statewide parcels and Baker County taxlots. The [plan](plan.json) budgets two float32 grids and two byte masks for one cell plus eight packed masks. The search is limited to parcels returned by the original high terrain masks. Extra nearby boundaries are display context only.

The scan excludes ambiguous records, non-private PAD-US fee land and TIGER tribal intersections before splitting disconnected components. Breadth-first growth adds up to four neighbours in descending high-point order. Each must share at least 20 m with a member. A chain cannot use two pieces of the same taxlot. Area and terrain refer to the connected pieces only. [Assembly evidence](assemblies.json) records those pieces, edges, growth order and route measurements.

The [report](report.json) counts 169 routed configurations, including component variants of the same parcel set. Of 18 passes, 13 overlap prior passes identified in `also_in`. Two remaining variants share the same taxlot set. Plot Swipe keeps the best tier then highest score per set. Passing combinations sharing any parcel count as a single site transitively. Seed totals overlap. The Oregon combination failed sustained steepness.

R0 uses the shared private tracked model and three-day capacity. The King County return measured 147.76669387845777 m, 2.23330612154223 m under 150 m. All other gates passed, so this card qualifies for discretion only. Road proximity does not establish winter access.

## Diagnostic evidence

The dossier preserves all alternatives with a diagnostic pass in the [merged shadow file](../or-gaps/shadow.json). Its Washington summary counts 10 R1 rows in four distinct sites and 17 R2 rows in eleven sites. Eight alternatives pass both diagnostic rungs. The twelfth R2 site overall is Baker County 10S43E02300 in Oregon. Site groups merge transitive overlaps by county and parcel within each state and rung. Never sum the rungs.

All 20 combinations lack verified R0 floors. A null vertical is unknown. The builder replays the same station selection from cached observations and requires exact agreement with every recorded fit. R0 for Baker comes from the Eastern Oregon evidence ledger and its original card. R1 uses the same regional crest as the source analysis. R2 flags cooperative stations individually. No control or leave-one-out analysis is included.

## Reproduction

Run `python scripts/snowrecon_pnw_assemblies.py` to replay the cached station evidence. Run `python scripts/snowrecon_pnw_expand.py` with the source sweep cache and empty scratch directory at `~/.cache/snowrecon/us/pnw-assemblies`. The builder checks 5 GiB free and limits scratch to 2 GiB. It needs all eight cell results before publishing. Remove that run's scratch files after validation. Run `python -m pytest tests/test_snowrecon_pnw_assemblies.py` for offline evidence checks and `node tests/pnw_assemblies_browser.cjs` for phone and desktop checks.
