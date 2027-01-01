# Carbon County and remaining Northwest coverage

[Carbon dossier](../../docs/snowrecon_us/discretion-wy/carbon-19820210000500.md) · [Phone cards](../../docs/snowrecon_us/discretion-wy/index.html)

## Carbon County

The [polygon ledger](carbon.json) uses county tax-year 2025 geometry, Wyoming 2026 parcels, PAD-US 4.0 Wyoming, NCED and BLM SMA. Geometry calculations use EPSG:5070. Each segments_m array follows the 164 consecutive pairs of original descent vertices in [#595](../snowrecon_us_interior80/native.json). No mapped fee segment intersects the descent. Both lots meet the 5 m rule individually on both fee maps. Retain the measured return. The conservation easement is a Rule 7 issue. Label percentages use the union within each layer, then the maximum across layers. The card maps show the earlier simplified, clipped terrain footprint. The label percentages use gross county geometry.

[Rule 10](checks.json) remains unresolved. Only classes, match counts and public parcel numbers are retained. Neither layout is a lead. The [benchmark replay](controls.json) used the unchanged M1-on module at 0105f964 and cached grid inputs.

## Wyoming retry

[All 30 previously unmatched routes](retry.json) received one Wyoming state parcel query each on 1 January 2027. Each request used the 10 m buffered line envelope and an exact intersection check. Twenty-nine envelopes returned no polygons. The other returned one polygon away from the trace. All 30 remain no_geometry (services3.arcgis.com). There was no private intersection to expand or measure. Missing records do not establish public ownership.

## Northwest closure

The [38-core table](closure.json) closes the Washington side of the EOR/Cascades survey as partial_final (nodata). All 25,472,135 missing cells lie in nominal product extents. The reason follows from complete coverage of each densified core by the indexed tile boxes and the previous successful wide mosaic with no finite samples for the missing cells. This is a data gap, not a negative terrain finding. The 3,541 earlier terminals are unchanged.

TNM Current metadata and HEAD checks on 1 January 2027 found no new product. The current objects for n50w122, n50w123 and n50w124 differ in size from the catalog metadata. All 12 object sizes match #595 transfer records or the shared n49w121 cache. All modification dates predate the last mosaic. No new wide raster reads.

## Reproduction

Use the existing GIS environment and cached #595 inputs. Run the steps in scripts/snowrecon_carbon83.py in order with controls, carbon, diligence, retry, closure and publish. The retry step preserves a receipt per route in the working directory. Do not repeat completed live queries. Offline checks use tests/test_carbon83.py and tests/carbon83_browser.cjs. The alternate public-fee branch test substitutes a mapped overlay as a cut, checks the clipped geometry and verifies that the measurement call receives the original array and affine. It does not invent an alternate return.

[Transfer and disk log](meter.json) includes discovery and repeated metadata queries. Shared tiles are unchanged.
