# Ravalli and Bitterroot parcel audit

This read-only evidence lane starts from #568 on main. SEARCH-GATE-2 remains at 4b4a85e5. No new lead or claim. Rule 7 has an empty handoff. Deed and exchange restrictions, easements, winter maintenance and sale status remain unknown.

## Rechecks from #568

The repeat window used the identical USGS Phase 4 B22 product, clipped geometry and grid. Only one product was available across that footprint. The same 167,996 required cells were absent and the mosaic hash was unchanged. No adjacent source filled the gap. One BLM retry after three seconds returned HTTP 500. Both findings remain pending. See data/snowrecon_us_ravalli75/followup.json.

## MT-2

The parcel has seven adjoining records and no same-block neighbour. Its point contact with the other reported site cannot carry a route. The highest cell is 1,980.868896484375 m. The mapped forest edge is 9.438436650471912 m away on PAD-US and 1.0114378435190954 m away on SMA. Even the nearest private cell lies 9.62670409729976 m from PAD-US forest. No dual-source high corner qualifies. These distances are separate from overlap width.

The 60 km station fit reproduces n = 6, r² = 0.5660574679814926 and a 1,608.4416198093156 m floor. The earlier diagnostic return was 162.80496320551674 m. Parcel lidar gives 128.331787109375 m, a 21.668212890625 m shortfall. All other shared gates clear. Road geometry intersects the parcel. The return base is 313.76097415503256 m from the mapped road. This is not winter access evidence.

## MT-10 · R2 shadow — not adopted — not a pass

The reported pair has R0 n = 7 and r² = 0.3415782766857998. Its earlier regional estimate of 226.0768932741314 m falls to 111.6768798828125 m on parcel lidar. All 28 connected layouts fail the R0 fit. One alternative changes the station set to eight and r² to 0.2795172297521649. No layout borrows the parent's floor. Shadow vertical and capacity use diagnostic R2 fits only. R0 capacity and supported vertical are unknown.

The 20 boundary-compliant options reach at most 129.133544921875 m. Four of the eight boundary comparisons reach 180.403076171875 m. All four require parcel 13117710101010000, whose PAD-US overlap width is 6.655124638643161 m. Boundary comparisons use the remaining private geometry and cannot qualify.

## Bitterroot

The ten BR footprints in data/snowrecon_story_facts_us.json have nine unqualified fits and one five-station near miss. BR-13096931101070000 has r² = 0.5635313251941062, a PAD-US overlap width of 8.71093715405486 m, and improvement and high-value flags. Its five clipped comparisons each return 79.9281005859375 m. The contiguous 13156420 and 13166514 clusters are mixed ownership. The 13166533 pair shares a block. Their combined fits all fail R0. No Ward Mountain or Bear Creek place label was found in the specified story facts or R2 dossiers. No geography was inferred from the names.

## Evidence and replay

The ledger records 179 directed adjoining checks on 27 lots. Only block identifiers and classes survive ownership matching. Graph expansion uses shared boundaries or qualifying overlaps. No positive gap or point contact joins lots. Each connected one-to-three-lot option containing an anchor is scored on its own clipped footprint. The three public layers are PAD-US fee, BLM SMA and Montana state land. The search uses no grid exclusion or return-bottom snow requirement.

The USGS 2019 Ravalli project supplied all five complete mosaics, including separate boundary comparisons. Destination cells were inverse-mapped to source indices and compared against the native pixels. All 14,332,167 finite comparisons matched, counting repeated windows. The shared route analysis uses a 3 m grid derived from the 1 m source. Exposure uses native elevation. Steep terrain remains a warning where both mapped routes avoid sustained steep sections.

The operating-land screen uses cadastral identity comparisons against mapped operating areas and the Yellowstone Club control, IRS Montana exempt-organization categories, OpenSkiMap and DNRC survey and subdivision flags. A negative match cannot establish clearance. High value uses three times the median assessed value per acre among the checked lots with values. Travel is straight-line distance from the footprint centroid. Raw identity data stays in memory.

Run with the existing project caches and an empty .west/br75. The follow-up command is deliberately separate to keep the BLM retry to one attempt. The disk log and source windows are in data/snowrecon_us_ravalli75/run.json.

```
python scripts/snowrecon_ravalli75.py zero
python scripts/snowrecon_ravalli75.py roots adjacency layers layouts comparison
python scripts/snowrecon_ravalli75.py acquire measure
python scripts/snowrecon_ravalli75.py clusters forest_edge travel cad publish
python -m pytest -q tests/test_search_gate2.py tests/test_ravalli75.py
NODE_PATH=.west/node_modules node tests/ravalli75_browser.cjs
```
