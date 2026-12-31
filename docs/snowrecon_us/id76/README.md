# Idaho · Benewah and the six private corridors

[Phone report](index.html) · [Measurements](sites.json) · [Initial 33 sets](queue.json) · [Eight further triples](extensions.json) · [Corridor ledger](corridors.geojson) · [Snow holds](floor_near_miss.json)

## Benewah

All 12 queued layouts and six additional connected triples missed the 150 m return. The best value in each group was **125.7196044921875 m**, short by **24.2803955078125 m**. The two-lot RP46N01E074503 + RP46N01W121200 ties the longest return. No lead or tier change. No new claim.

The [original #405 measurement](../../../data/snowrecon_us_benewah_lidar.json) of FSE-291-ID-49468D04D3066FF9 remains discretion only at 149.01953125 m, short by 0.98046875 m. [#460](../../../data/snowrecon_us_exposure/finish.md) checked 11 neighbours and 56 extensions. The common-grid replay there was 149.014404296875 m. None improved it. The present lot sets are distinct from both those sets and the [earlier steep rechecks](../../../data/snowrecon_us_id_counties_follow.json).

The county records were compared in memory. Only local block numbers and classes survive. Each direct pair was also queried from the adjoining lot to find triples whose last member misses the starting parcel. A block number has meaning only inside its query. The eight four- and five-lot reserves are listed separately. They were outside the 12-layout queue.

For each lot the screen checks PAD-US 4.0 fee land, Idaho management and BLM SMA separately. A depth over 5 m suffices to hold a lot. Where depths pass, widths must also be at most 5 m. Remove overlaps before connectivity, snow and route tests. The clipped Benewah unions have either six stations at r² 0.9482581931856949 and 1319.7895291099082 m, or seven at r² 0.9399737171815632 and 1326.0500388227629 m. Each fit uses the final union, with a 60 km search.

The two #405 USGS 1 m x54y525 products are ID_NorthCentral_D22 and ID_NorthernID_2019_D19. The first alone had gaps. The second supplies native observations only where the first has no value. Each source window is compared cell by cell after alignment, with hashes in the measurement file. The two mosaics cover the original and additional layouts separately. All 18 footprints including 5 m halos have zero missing required cells. The route grid uses 3 m bilinear sampling. The exposure calculation uses native cells. The evidence includes roads, cat and return lines, sustained steep sections, steep share, exposure and all seven raw gate margins. All 18 returns and 14 cat routes avoid sustained steep terrain. The return misses alone rule out discretion.

The eight county records all supplied mailing comparisons. The state service supplied none. The operating area, run and lift screen, operating-name comparison, county description screen and Idaho IRS ski or club checks found no trigger. An unrelated tax-exempt match cannot exclude. County improvement flags were negative. Each county work-value field was below $1 million. The assessed total and high-assessment status remain unknown without a verified valuation roll. Company relationships, resort subdivision status, zoning, title, land swaps, deed limits, easements, winter maintenance and availability for sale remain unresolved. No site advanced to a due-diligence handoff. The seven travel distances are in km.

## Earlier corridors

| #573 rank | County | Outcome |
|---|---|---|
| 7 | Boundary | Both layouts disconnected after clipping. |
| 9 | Boundary | RP61N02E184810A has five stations at r² 0.6890767269917484. |
| 14 | Boundary | Two unverified edges or inholdings and a four-station triple. |
| 17 | Bonner | Two three-station fits. |
| 35 | Benewah | 18 lidar misses, eight reserves and four unverified edges or inholdings. |
| 40 | Bonner | Two four-station fits. The extra triple includes RPE0077008000AA with public depth 18.05319798217922 m on PAD-US, 19.105303633458625 m on Idaho and 18.109857493583604 m on SMA. |

Three earlier 1 m returns remain five-station holds. They measure 171.4368896484375 m, 128.19677734375 m and 50.213134765625 m. The [inventory](floor_near_miss.json) retains the earlier 56 site and 100 alternative fits, the corridor fit and the three measured holds. These groups overlap.

## Regional continuation

The [control replay](calibration.json) used the unchanged SEARCH-GATE-2 module at 4b4a85e5bd7bef01148417313d1a97dce9e0ba1e. The Sweet Grass trio ranked first with a 2236.420707153126 m floor, 482.558837890625 m return and 804.4054647218741 m supported vertical under steep review. Its coarse route reaches below the floor. Yellowstone Club was excluded and sorted last.

Seven runs screened the 772 previously open windows. Of all 1,368 windows, 1,356 have complete grids. Twelve at the northern border have missing cells and remain partially open. The [ledger](index.json) identifies each partial window and its exact missing cell count. No grid was filled across gaps.

The new runs found 28,637,155 qualifying origins and 207,967 within-batch bottom representatives. Of 3,675 upper checks, 280 reached the seven shortlists. PAD-US covered 256 lines completely. Nine gaps have no verified eligible parcel, one Blaine line awaits a service retry and 14 led to [nine Kootenai starting lots](regional-blocks.json).

The BLM SMA envelope returned HTTP 500. The agency-code query and individual non-private polygons succeeded. The undetermined polygon had zero intersection with all 30 checked lots. Of [161 connected sets](regional-layouts.json), 60 need boundary review and all 101 others lack an R0 floor. Of those 101, 94 also lack a confirmed edge or verified inholding, three disconnect after clipping, and one is a larger reserve. None qualified for lidar.

Only the 772 previously open windows were scheduled. The terrain graph spans the full finite 10 km core and 2 km halo on each side. No hint clipping or return-bottom floor restriction. The original region selects origins. The bottom determines jurisdiction after tracing. No Montana bottom enters the Idaho shortlist. The screen ranks maximum drop by reachable bottom within each run and tests upper terrain in descending order up to 40 qualifying routes per batch. Node floors on all these routes are provisional. Batch counts can share bottoms across seams. These 10 m lines are terrain comparisons only. They require parcel, own-floor, native lidar and affiliation checks before any lead decision.

The [combined terrain file](terrain.geojson) de-duplicates batch finalists at the same bottom, retaining the greatest drop. The [parcel meter](gap-meter.json) covers line queries where PAD-US leaves any gap. County services returning zero records cannot establish private land. These comparisons carry no site classification.

The [availability probes](availability.json) repeat only the original service request. Valley returned 675 records and Blaine timed out, so Blaine remains pending_retry. The old mask plays no part in the terrain search.

## Reproduction

Replay from the original Idaho 20.76 branch commit, which pins the shared module before #576. Use the project geospatial environment with the same shared source caches. The commands use three dedicated scratch directories. The regional script removes its own temporary grids after their last dependent batch. Shared tiles are read only. Live availability and transfer counts can change.

```sh
export SNOW_NEIGHBOUR_WORK="$(mktemp -d)"
for step in controls setup follow extend additional counties publish; do
  python scripts/snowrecon_id76.py "$step" || exit 1
done
SNOW_NEIGHBOUR_WORK="$(mktemp -d)" python scripts/snowrecon_id76_windows.py 0 1 2 3 4 5 6
python scripts/snowrecon_id76.py summary
export SNOW_NEIGHBOUR_WORK="$(mktemp -d)"
python scripts/snowrecon_id76.py gaps
python scripts/snowrecon_id76.py regional
python -m pytest -q tests/test_id76.py tests/test_id74.py tests/test_search_gate2.py
node tests/id76_browser.cjs
```

The [site meter](meter.json) includes calibration and preliminary source reads. The [regional ledger](index.json) links each independent run to its byte count, disk samples, available tiles, upper checks and shortlisted lines.
