# Swan, Big Belts and nearby Montana ranges

Open `#snowrecon-swan-bigbelt` in Plot Swipe. This shard uses the shared Montana viewer. Rows include all passes, discretion, near and unverified results, plus the highest-scoring failed example per routed window. Totals in the report cover all routed candidates. A site is a connected component of pass rows sharing at least one parcel, including transitive links. Separate bordering parcels can count as separate sites.

## Results

| Range | Screened | Private | In terrain mask | Assemblies | Routed | Pass rows | Distinct pass sites |
|---|---:|---:|---:|---:|---:|---:|---:|
| Swan and Seeley-Clearwater | 3,370 | 2,485 | 496 | 1,095 | 0 | 0 | 0 |
| Big Belts | 675 | 385 | 117 | 79 | 69 | 6 | 5 |
| Madison west | 1,424 | 1,113 | 48 | 13 | 43 | 0 | 0 |
| Sapphires and Skalkaho | 49 | 27 | 0 | 0 | 0 | 0 | 0 |
| Garnet | 563 | 432 | 1 | 0 | 0 | 0 | 0 |
| Total | 6,081 | 4,442 | 662 | 1,187 | 112 | 6 | 5 |

The 112 routed candidates include 97 failures, nine unverified results and no near or discretion results. Two short returns have missing snow evidence. All six passes lie in the southeast Big Belt window. Broadwater parcel 43159405101010000 clears the supported vertical cutoff by less than a metre. Its fitted standard error is about 40 m. Treat the result as a screening lead.

## Rebuild

From the repository root with the SnowRecon Python dependencies, run `python scripts/snowrecon_swan.py fits` and publish fits.json before running `python scripts/snowrecon_swan.py build`. The build requires the shared #176 evaluator. For the pre-merge checkout use its exact shared module and config as follows.

```sh
pin=92a5f2440bade1cca605e34827e0df6f3abeab5e
tmp=$(mktemp -d)
mkdir "$tmp/scripts"
ln -s "$PWD/docs" "$tmp/docs"
ln -s "$PWD/data" "$tmp/data"
for ext in py json
do
  git show "$pin:scripts/snowrecon_us_gates.$ext" > "$tmp/scripts/snowrecon_us_gates.$ext"
done
PYTHONPATH="$tmp/scripts:scripts" python -m snowrecon_swan build
```

Raw data stays in `~/.cache/snowrecon/us/`. Fits use the default station selection and McCall crossing. No crest variant. Window fits control the 10 m USGS 3DEP connected-component mask, starting one standard error below the snow line and requiring 150 m relief above it. An unqualified window uses a terrain-only mask and keeps its snow evidence unverified. In qualifying windows the shared model refits at each candidate centroid. A missing fit cannot yield a pass or discretion.

## Reading the report

- Records count DNRC vacant and improved features returned inside each query envelope. Screened counts unique, valid single polygons by centroid with a 1,050 m terrain buffer and an eligible DNRC county code. Windows with an empty terrain mask skip parcel acquisition.
- Exclude all TIGER 2025 AIANNH intersections and all positive-area PAD-US fee overlaps except PVT. Private is a candidate classification only. Aerial boundaries, title, sale status, winter access and permits need independent verification.
- In-mask singles touch the relief mask. Assemblies share at least 20 m of edge and are capped at 200 ha. The cap does not apply to individual parcels. The assembly search includes qualifying pairs and greedy shared-edge merges.
- TIGER 2025 S1100, S1200 and S1400 road distance and raw relief screen candidates before routing. Decisions use full precision. The display truncates metres to centimetres. The active four-rider capacity and all terrain thresholds come from the shared evaluator.
- Context within 50 m includes public fee land, PAD-US 4.1 wilderness and scenic/botanical/volcanic designations, and the USFS inventoried roadless baseline. These flags confer no access rights. Neighbor lines show nearby mapped vacant and improved parcels only.
