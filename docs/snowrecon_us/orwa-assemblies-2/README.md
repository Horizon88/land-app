# Eastern Oregon and Washington assemblies, wave two

[Open Plot Swipe](../../index.html#snowrecon-orwa-assemblies-2) for the five Cowlitz County cards. The passing pair and its three discretion variants represent one site. The fifth card is a separate capacity near miss. Decisions and comment pins use the shared Plot Swipe controls.

## Eastern Oregon

The north Blues and Elkhorns search is closed under R0 for the specified cells and sources. Cells 184, 185, 203, 204 and 223 yielded two unused Baker seeds and one unique routed assembly. It repeats a previously unpublished pair. The pair has 226.84765625 m above the local snow line but only 51.81208880551185 m of intermediate return, no qualifying transport and less than one day of capacity. It failed. The earlier Baker seed 07S38E3100500 was already included in wave one.

The [regional evidence](../east-or/closeout.json) has no qualifying fit in the Wallowas or Steens. Snow there remains unverified. No diagnostic snow fit changes a decision.

## Method

The [inventory](seeds.json) replays 204 routed records and 23 earlier screening rejections. Pool A requires a previously unpublished routing failure on return, vertical or capacity with a verified R0 floor. Pool B requires a single relief or road rejection touching Forest Service fee land or, in Washington, state natural resources land. No eligible pool B record touched that land. A 50 m proximity flag influences neighbour ordering only. The exact boundary measurement counts overlapping public segments once. No routed assembly has measured public frontage.

For each of 17 seeds the scan requests same-county parcels in a two-kilometre envelope. It excludes non-private PAD-US fee land and TIGER tribal intersections before growth. It skips ambiguous and detached neighbours. Growth branches once per eligible first addition, then favours forest frontage, proximity and longer common edges up to five lots. Every addition shares at least 20 m. This is a bounded search. The [audit](assemblies.json) contains the member outlines, links and measurements. The [report](report.json) counts repeated configurations once, with 27 previously published overlaps cross-referenced before routing.

The shared gates use the R0 fit at each assembly centroid. Adding a parcel can change the station sample. At the passing pair the floor is 1019.3874065543723 m. At the three larger variants the floor is 1029.5075380413568 m, leaving 148.12539652895566 m of supported vertical. All three meet every other gate. Winter road maintenance remains unverified.

## Reproduction

Run `python scripts/snowrecon_orwa_assemblies2.py` with the original PNW sweep cache and an empty `~/.cache/snowrecon/us/orwa-assemblies-2` directory. The scan checks 5 GiB free and limits scratch to 2 GiB. It uses cached 3DEP tiles first and reads missing elevation by range from the staged USGS source. Source responses must match the requested field lists and counts. Clear the dedicated scratch after validation. The offline checks run with `python -m pytest tests/test_snowrecon_orwa_assemblies2.py` and `node tests/pnw_assemblies_browser.cjs`.
