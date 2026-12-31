# Davis and Cache decisions · 31 December 2026

[Phone dossier](../../docs/snowrecon_us/ut72.html) · [Criteria committed first](verdict.md) · [Measurements and outlines](review.json)

This follow-up reads #557 at 7f436f768b369d0c47a80d4dd5085600cf66a9c7. It preserves the original [cards](../ut71/cards.json), singles, claims, rankings and exclusions. The return is the 1 m source measurement through the shared 3 m analysis grid. The mapped routes are modelled, with no field validation.

## pending_regate (v20.74)

The old search mask excluded entire lots and the return calculation required the bottom to reach the snow floor. Both restrictions are suspended. All terrain figures below are historical diagnostics. Utah and every measured layout remain open for reassessment. Missing lidar controls and the separate ownership, travel and resort checks remain on record.

**Davis · pending_regate.** 040570001 + 040580022 returns 148.219970703125 m, short by 1.780029296875 m. The cat route and return avoid the sustained section over 35°, so keep the steep warning and avalanche exposure. Verify ownership, indirect resort ties, access rights and winter service before considering discretion. Both lots are tax exempt. UGRC LIR omits identity fields and the [county viewer](https://webportal.daviscountyutah.gov/App/PropertySearch/) has an interactive challenge. No owner comparison was possible. Four private neighbours among ten contacts account for the possible extensions.

* Adding 040580021 leaves the return unchanged and raises capacity from 5.209701494291973 to 5.504118536531169 days. The 040590001 alternative lacks 553,913 required native cells. Both remain geometry comparisons only.
* 040580011 touches at a point. The public overlap on 040560001 measures 40.99519440495165 m wide on PAD-US, 41.9409313788567 m on SMA and 39.97437165182981 m on Utah's layer. Each exceeds 5 m.

**Cache · pending_regate.** 16-021-0001 + 16-021-0002 returns 144.2626953125 m, short by 5.7373046875 m. The additional same-owner contact is point-only. Among 19 contacts, 17 are private including three in Weber. Only 16-022-0008 matches the anonymous block and mailing unit. It meets 16-021-0002 at a point with zero shared edge. The two deeper Weber cadastral overlaps remain conflicts, with exact depths in [contacts](contacts.json). Different blocks never qualify as common ownership.

## Evidence limits

* The rings use both original UGRC footprints, checking every county within 100 m, retaining every intersection and gap ≤5 m. Display outlines are simplified by 2 m. See #557's per-lot boundary cuts and [neighbour ledger](../ut71/neighbours.json.gz).
* [Affiliation](affiliation.json) compares the Cache block and private neighbours against 77 Weber resort records, 13,283 Utah IRS exempt records and operating, developer and parent terms. Only anonymous flags and classes survive. #557's operating-area map and subdivision checks cannot establish absence. County zoning was available for Cache. Davis zoning and indirect affiliations remain unknown. No registry queries or outreach.
* [Value](value.json) uses the $1 million total trigger or at least three times the county class median per hectare. The second Cache lot has two LIR rows, retained separately. Do not add the counts. On the first Cache lot a reported house conflicts with vacant classification, no positive county building field and no mapped footprint. Treat as a building warning.
* [Map checks](mapped.json) use PAD-US 4 easements, Utah conservation easements, NCED, Microsoft footprints and Cache plow lines 1 and 2. Zero map overlap cannot clear deed, exchange or easement terms. Only unnamed local TIGER roads intersect the footprints. Winter access, legal rights and active sale status are unknown as of this review. No listing feed was verified. Seven travel distances per layout come from #557.
* [USGS archive](inventory.json) includes older one_meter filenames. Seven layouts have complete native aligned grids and 5 m halos. See [alternate sources](alternates.json) for catalog gaps. Salt Lake lacks 6,939 native cells. [Same-project class-2 points](control.json) exceeded the strict 0.5 m bound at 91 of 13,116 aligned native centres, maximum 1.0599511718751273 m. No fill. The independent [Central Utah QL2 controls](calibration.json) on two separated Tooele footprints both gave zero vertical and return deltas and unchanged steep class. Salt Lake therefore uses the complete state DEM alone and misses by 37.774169921875 m. The two [Heber–Uintah state windows](coverage.json) have full pixel coverage but no two matching native controls. Central Utah calibration cannot transfer. No measurement or verdict is inferred from those pixels.
* Tooele 06-046-0-0005 returns 180.304931640625 m but supports only 1.3952532239593587 days. All other measured singles in this follow-up miss 150 m. No approval or promotion path exists here.

## Replay

Use the #557 environment, original lane scratch and shared PDAL installation. Keep shared tiles. Run from the repository root. The public service responses can change. The acquisition meter includes retries and exploratory metadata reads.

```sh
set -e
export PYTHONPATH=scripts:data/snowrecon_us_ak64:data/snowrecon_us_mask70:data/ut71:data/ut72
for stage in joins affiliation value catalog native additions alternates control state coverage calibrate publish
do
  python "data/ut72/${stage}72.py"
done
python -m pytest -q data/ut72/test_dossier.py data/ut71/test_ut71.py
node tests/ut72_browser.cjs
```
