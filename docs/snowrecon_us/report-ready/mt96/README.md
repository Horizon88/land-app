# MT96 evidence and Montana stop replay

[Phone report](../mt96-157.html) · [Text](../mt96-157.md) · [Exact inventory](inventory.json)

## Interpretation

The mapped-distance question is the one already raised for [#689](https://github.com/Horizon88/land-app/pull/689). The straight-line test measures distance to TIGER 2025 S1100, S1200 or S1400. A path confined to private land, proof of passage and winter maintenance are independent checks. The ordered transect is a distance witness. No route across federal land is proposed. Agency inventory hits or polygon intersections never establish a public right. The county archive returned an application shell, the minutes and petition pages were unavailable and a review of the underlying instruments remains unresolved. URLs, dates, response failures and byte reservations are retained in the [redacted ledger](requests.json).

The [pair replay](loop.json) reproduces the published hash. The [native source and identity record](../../reach109/native.json), [capacity for each set](../../reach109/capacity.json), [track measurements](../../reach109/variants.json), [short-loop exposure by segment](../../reach109/exposure.json) and [original neighbourhood](../../mt96/neighbours.json) remain unchanged. Site-specific gating uses the union of retained lots. Regional grids are caches only. Exact exposure uses positive drops to D8 entries in a 50 m buffer. The [inactive policy](status.json) is an illustration of deed and availability disclosure only.

## Population and limits

The inventory reads JSON ledgers changed between the parent of #439 and #689, keyed by sorted Montana geocodes. It preserves repeated measurements and the path to each source. The primary filter uses numeric gate values, rejects missing cells and separates prior coarse comparisons and recorded exclusions. Ambiguous historical records without a verified endpoint cannot establish a road-only failure. A recorded connected path ending in a touched 3 m cell gives a conservative upper bound when its length plus half the cell diagonal is ≤1,000 m. Supporting paths are matched by parcel set and exact return. No parcel-boundary distance substitutes for a stop measurement.

| Disposition | Sets |
|---|---:|
| Measured again | 15 |
| Pending at the cap | 165 |
| Endpoint unresolved | 33 |
| In reach by path bound | 58 |
| Outside bands or additional failures | 275 |
| Prior coarse references | 20 |
| Floor near misses | 29 |
| MT96 separate control | 10 |
| Park region | 321 |
| Lincoln | 35 |
| Sweet Grass area | 6 |
| Carbon native rows | 0 |

[Carbon coverage](../../park101/windows.json) remains separate. [Park](../../discretion-mt/park-49052034401010000.md) stays discretion_final at 2.1502685546875 m short. [Sweet Grass](../../sweetgrass-result/index.md) retains its title and winter hold.

Madison used the five [recovery layouts](../../pending89/review.json) first. The [floor sensitivity check](../../site91/site.json) applies even where the footprint brings in a seventh station. Meagher used the ten smallest sets in the height band of rank 294, with ties ordered by geocode. The earlier 183.8560791015625 m Meagher measurement used a different grid and floor. It is retained in the inventory. The aligned rank-294 replay compares against its own prior values. The same-grid test requires an equal or higher maximum for every set. The full-window elevation hashes match, although interim missing counts differ with the rectangular cache extent. Maximum per-stop drops are optimistic bounds before checking start elevation. No endpoint meets both tests even without that restriction. Overlapping sets may share endpoints.

[Madison stops](madison/stops.json) · [Meagher stops](meagher/stops.json) · [Madison boundary](madison/upper-boundary.json) · [Meagher boundary](meagher/upper-boundary.json) · [Operating checks](regional/land.json)

## Replay

Use the existing shared caches and SnowRecon Python environment. Run from the repository root. Live inputs may drift. Publication removes only the dedicated report110 scratch directory. The regional pass uses two native grids for 15 parcel sets. No shared scoring or gate files change.

```sh
python scripts/snowrecon_report110.py refresh control
python scripts/snowrecon_chain110.py chain rights grants
python scripts/snowrecon_records110.py catalogs pages archive static
python scripts/snowrecon_control110.py
python scripts/snowrecon_mtstops110.py prepare acquire run
python scripts/snowrecon_mtstops110.py meagher prepare acquire run
python scripts/snowrecon_report110.py compare
python scripts/snowrecon_population110.py
python scripts/snowrecon_publish_mt110.py build clean
python -m pytest -q tests/test_report110.py tests/test_reach109.py
NODE_PATH=.west/node_modules node tests/report110_browser.cjs
```
