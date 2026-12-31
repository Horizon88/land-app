# Idaho M1 return review

The 500 original Idaho measurements represent 425 distinct lot sets. Of these, 376 have one observation, 23 have two and 26 have three. The 415 eligible sets and 85 eligible additions share **two return lines**. None reaches 150 m. All 510 measured layouts retain raw fail for sustained steep terrain and intermediate return. The 500 review items include 22 options with two or three lots. No pass, lead, tier, claim or score is added.

| County | Original sets | New combinations | Discretion review | Boundary hold | Return (m) | Short (m) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Shoshone | 14 | 13 | 8 | 19 | 149.95263671875 | 0.04736328125 |
| Benewah | 411 | 81 | 492 | 0 | 149.014404296875 | 0.985595703125 |

## Evidence

* [Records](records.json) keeps every source path, measured return, shortfall and gates. The original Shoshone figure was 149.9532470703125 m. Benewah sources gave 149.014404296875–149.0211181640625 m. The common grid replay uses its own sampling alignment and the R0 fit for each clipped private footprint. It does not replace earlier measurements or remove smaller layouts.
* [Tables](../../docs/snowrecon_us/id79/review.json) keys all three lists to the exact sets in rows. Each original links to all strict supersets through five lots. The source range is separate from the replay. Shoshone uses 1346.7334842617952 m. Benewah uses 1319.7895291099082 or 1326.0500388227629 m according to the station selection. All fits qualify.
* [UsaC](usac.json) consumes the pinned #582 report, including the 12 queued sets and six other measurements. None intersect this queue by exact lot set. The strongest return there was 125.7196044921875 m, short by 24.2803955078125 m. [Outside scope](outside.json) identifies rows 47/48 as Montana owner-block layouts and their two source duplicates. The remaining 13 of the 517 observations are Utah. No western inholdings search here.
* [Lot ledger](../../docs/snowrecon_us/id79/lots.json) covers 265 directed neighbour checks across 38 lots. Block numbers are county-local. Grouping uses county records in memory. Extensions require a common edge or permitted overlap. The clipped private footprint must retain every lot together. Width and depth must each be at most 5 m on PAD-US, IDL and SMA. Ten original Shoshone layouts have lidar and a boundary hold. Nine additions stopped at that hold before measurement. Null checks there mean unmeasured.
* [Audit](audit.json) gives native source windows, identity comparisons, disk minimum, meter, module and operating map pins. USGS 1 m terrain feeds the existing 3 m route grid. Both routes must stay within the footprint and avoid the sustained cells. The #453 exposure calculation traces D8 on the native grid, then limits sources to each layout. Each distinct return is checked against the unfactored function. Exposure is a terrain warning and does not establish avalanche safety.
* [Handoff](../../docs/snowrecon_us/id79/handoff.json) records seven travel distances in km, diligence unknowns and open Rule 10 work. Mapped areas including Silver Mountain Resort and Lookout Pass, runs, lifts, operating names and Idaho IRS classification produced no triggers. Shoshone lacks a county mailing tuple. Benewah lacks zoning. The state lookup returned no matching records. Verify corporate links, official boundaries and subdivision status before any promotion. The previous Benewah title and listing evidence is referenced only on the exact five-lot match.

## Reproduction

Use the SnowRecon environment and shared Idaho, road, snow, access and OpenSkiMap caches. The working directory is ignored. Run acquisition and replay separately so the multiprocessing workers start with clean state.

```sh
python scripts/snowrecon_id79.py queue parcels layers extra_rings second plans rules travel
python scripts/snowrecon_id79.py grids
python scripts/snowrecon_id79.py compute
python scripts/snowrecon_id79.py exposures publish
python -m pytest -q tests/test_id79.py tests/test_search_gate2.py data/gate76d/test_module.py -k 'not test_m2'
NODE_PATH=.west/node_modules node tests/id79_browser.cjs
```
