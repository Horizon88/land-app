# Title, minerals and availability • 30 December 2026

[Inactive comparison](deed-15.md) · [Lot measurements](../../data/snowrecon_us_deed_15.json) · [Public source attempts](../../data/snowrecon_us_deed_sources.json)

The 14 non-Sweet-Grass layouts in the #411 comparison remain leads with open items. Four #414 Broadwater alternatives and the preferred Meagher pair share land with those layouts. The Shoshone sensitivity check remains discretion only. Its center return was 149.9532470703125 m, 0.0467529296875 m below 150 m. The inventory includes all 29 distinct lots in these checks and the Broadwater runners. No new screening, travel estimates, independent site counts or published tier changes. Original and proposed layouts retain their own Getting-there distances in the comparison file.

## Title evidence

The public GLO patent API returned 401. We intersected each mapped lot with BLM CadNSDI second divisions, including government lots, and compared the sections with the #393/#397 public patent extracts. Six lots have cash-entry leads. All are **section matches only**. The aliquots describe the present footprint. The extract lacks patent aliquots, so it cannot prove a conveyance. A no-record result applies only to the checked sources. Federal reservation flags do not identify ditch or right-of-way terms. Those terms, current restrictions and ownership of minerals remain unknown.

Geometry queries also covered MLRS acquisitions, historic sales and Forest Service exchange project boundaries. Bonner case IDIDAA 025544 (Clarke-McNary) intersects RP57N03W011502A and RP57N03W020301A. Check the recorded description before relying on either boundary. The index does not establish an exchange patent. Montana exchange notices and land banking are partial indexes. Idaho exchange and sale pages timed out. Recorder links are referrals. No recorded deeds were obtained.

## Subsurface

Montana mineral interests use the BLM subsurface polygon layer. Densify geographic edges to 0.0001° and intersect in EPSG:5070, unioning overlapping interests once per lot. The exact measurements below use gross cadastral geometry. Narrow differences between map boundaries need survey review.

| Parcel | Federal mineral area in m² | Active lease or claim overlap found |
|---|---:|---|
| 43169521302010000 | 0 | No |
| 43169533101010000 | 90.9205115584065 | No |
| 43169519101010000 | 468.94089962883453 | No |

Idaho federal mineral polygon coverage could not be verified. Its area and percentage are null. The federal oil and gas, geothermal, mining and state activity checks still ran. Only active or authorized cases with positive-area overlap count. A nearby Park oil and gas case about 0.005 m from one lot is a survey concern. No mapped active overlap was found on any checked footprint. A zero does not establish private mineral title.

## Park easement review

ASM-MT-BC680900DA48F490 retains its earlier 99.95766788381384% mapped figure. Fresh intersections against the two gross cadastral lots give 99.99674648421826% in the state library, 99.9576471787819% in NCED and 99.92437332677105% in PAD-US 4.0. Each layer has different boundaries. The state layer has dates in 1992, 2013 and 2023. NCED and PAD-US identify permanent NGO easements from 1992 and 1997. The specific purposes and public-access flags are unknown. Subdivision or development may be restricted. No recorded terms were available in the checked sources.

**Draft for Park County • unsent**

Please provide the recording references, instruments, amendments and map exhibits for conservation easements affecting parcels 49034206301010000 and 49043131301010000. NCED references 20449 and 20185 are map identifiers. Please include any provisions covering subdivision, structures, winter recreation, motorized access and public entry.

## Sale search

The #393 parcel-ID and point-in-polygon match was repeated across four listing snapshots. The 250 m buffer is for nearby leads only. No direct match was found. LandWatch, Land.com, LandSearch, LandFlip and Land And Farm returned 403 on the Broadwater probes. We did not attempt to bypass those blocks. The Park delinquency list and Shoshone tax-deed auction PDF had no exact parcel ID in extracted text. Alternate identifiers and unpublished lists remain unchecked. The sources file records unavailable county pages. Tax delinquency alone does not mean a property is for sale.

## Reproduction

Use the pinned #411 modules to keep both decision functions unchanged. From the repository root run

```sh
rules=$(mktemp -d)
for f in snowrecon_lead_verdicts snowrecon_rule6; do
  git show cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9:scripts/$f.py > "$rules/$f.py"
done
PYTHONPATH="$rules" python3 scripts/snowrecon_deed_15.py
```

The comparison uses #414 and the Meagher and Shoshone evidence commits named in the measurements file. It preserves the original policy inputs for other lanes. An inactive verdict is never a recommendation. For a new live geometry and listing snapshot, use the cached PAD-US Montana archive, local listings and the collector with an empty scratch directory. The dated public-page log is separate. The collector guards 5 GiB free and caps ArcGIS transfers at 300 MiB. No elevation downloads.
