# Ravalli 51 · evidence guide

[Phone report](../ravalli-163.html) · [Exact results](../ravalli-163.md)

## Scope and replay

The five-lot reference and two-lot loop are measured independently. Source parcel geometry is retained in geographic coordinates, permitted geometry in EPSG:5070 and native terrain in the UTM zone listed in each window record. Only the original five and the pair receive site conclusions. The additional Q6 layouts compare terrain. The seven deferred chain rows retain their separate prior block and public-overlap audit in [queue A](../../mtqueue111/chain/upper-boundary.json).

The stop search retains the best start per endpoint. The avoidance test first records the full 45 paths and then repeats the dynamic program with intersecting edges disabled, so alternative paths to an existing stop can compete. The 15-lot bound uses all connected Q6 ground, with no floor or acreage credit. It asks whether even an unrestricted subset could improve the return or road distance. Its second run excludes edges touching the mapped state conservation polygons. Neither operation edits parcel geometry. The county layer provides an independent area check.

Rule 10 combines individual comparisons with the published Nordic point and club map. The club map uses boat ramp parking. A precise base parcel remains unverified. The county map links a public document that returned 403. Only its source layer and response status were retained. All identities and full postal comparisons remain in memory. Service requests are logged with parameter digests. No personal records are required to render the report.

## Offline

Run `python scripts/snowrecon_publish_ravalli112.py build` from the project root. This preserves the reviewed text above the neighbour ledger and refreshes the tables and HTML. Test with `python -m pytest tests/test_ravalli112.py` and `node tests/ravalli112_browser.cjs` using local Playwright and Chrome.

## Collection provenance

The following stages used the project environment, local OpenSkiMap and travel caches, the frozen #701 inputs and free public services. They require a fresh output directory. The public attachment was checked once. Do not retry blocked endpoints.

```sh
python scripts/snowrecon_ravalli112.py control maps permits como
python scripts/snowrecon_ravalli_blocks112.py contacts prepare measure
python scripts/snowrecon_ravalli_sources112.py land roads pages extended more evidence trailhead darby
python scripts/snowrecon_ravalli_terms112.py
python scripts/snowrecon_ravalli_routes112.py county_check canopy flow avoidance bound pair_check
python scripts/snowrecon_ravalli_blocks112.py chain
python scripts/snowrecon_publish_ravalli112.py clean build
```

The 2024 canopy export uses nearest-neighbour sampling aligned to the native grid. D8 routes to first entry in a 50 m buffer are grouped by distance along the published return. The area count is sensitive to the parcel mask. Off-site terrain is still relevant.
