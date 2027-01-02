# Five-station replay · Idaho, eastern Oregon and Washington

No comparison reached six stations within 60 km. This is a search audit. It does not change any prior site classification.

## Reading the ledgers

- `layouts.json` groups 890 source layout keys. `population.json` retains all 1,055 distinct positions for those keys, including 246 corner observations. Identical lot sets at identical coordinates share one row with all source references. Opaque identifiers are source-specific. Do not infer distinct properties from the number of keys or join two different source codes by proximity.
- `fit.stations` is in increasing distance order. Entries 6 and 7 give distance in km and initial WGS84 bearing clockwise from north. The cached gate uses spherical distance for inclusion. The generator checks the archived n, r², floor and available station IDs before trying extensions. A null floor is unusable.
- The gate retained 71 positions for edge research. Of these, 22 had Grant comparisons, eight had historical diagnostics, seven had no eligible layout, one crossed blocks and 33 lacked a verified cached combination. The original records remain available regardless of the extended estimate.
- `extensions.json` contains both fits and distances to the union of both station lists. There are 124 comparisons of 36 extended sets in Grant, plus 20 historical comparisons of eight sets. The latter have no demonstrated role and cannot advance. Missing figures are unknown. The 10 m minimum change for a possible terrain role is a local screen for grid noise. It has no effect on the six-station outcome.
- `missing.json` lists 275 unlocated observations separately. These include 235 high cells and six layouts from #672, 28 older footprint observations from #666 and six unverified #675 records. For 269, the station set reproduces the archived fit. The other six lack station lists. None has a usable original coordinate in the consulted ledgers. Their sixth and seventh distances remain unknown.
- No layout reached native terrain evaluation. Access, capacity, avalanche exposure and due diligence remain unresolved. No new reported or picked plots. No photo requirement was triggered.

## Source boundaries

Grant #748 contributed 144 five-station and eight weak fits. The best 52.7890625 m native result in that run belongs to a separate qualified-floor subset. The estimates here use the cached #74 calibration (raw return times P90, or median rank divided by median and multiplied by P90). The three archived Idaho measurements remain separate from estimates.

The source references include #200, #520, #541, #550, #595, #623, #638, #662, #666 and #674 for eastern Oregon, with #737 providing the corner dispositions. Idaho uses #573, #582, #594, #672, #675 and #679 including the #636 comparisons. Two Clearwater singles have no matching positive edge and retain their earlier identity holds. Washington uses #679 with the #690 centroid register. Unverified identities, prior resort exclusions and public land cannot advance. Cascades lidar work and Nevada are outside this audit.

## Offline reproduction

With the existing snowline, public masks and Grant terrain caches available, run from the repository root:

    .venv/bin/python scripts/snowrecon_extension119.py
    .venv/bin/python scripts/snowrecon_publish_extension119.py
    NODE_PATH=.west/node_modules node scripts/dossier_targets.mjs
    .venv/bin/python -m pytest -q tests/test_extension119.py
    NODE_PATH=.west/node_modules node tests/extension119_browser.cjs

The disk log is append-only across builds. The browser fixture serves repository files in memory and blocks external requests.
