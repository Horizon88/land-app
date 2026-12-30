# Original-lot review · 30 December 2026

[Meagher card](../../index.html?plot=FSE-40-MT-9E932E6F128AC778#snowrecon-fs-edge) · [Comparison inputs](inputs.json) · [Card lines and amber footprints](cards.json)

Twelve original sites include 25 lots. The unchanged #411 comparison moves
the five forest-edge rows below from open to reportable with stated unknowns.
No site has continuous verified legal and winter access. None has proved
sale availability or cleared title. No new pass or claim results from this review.

| Site | Evidence added or reconciled |
|---|---|
| [Gallatin](FSE-12-MT-60E3C205A81184DA.json) | Company class. A patent section match does not establish a conveyance. |
| [Park pair](FSE-13-MT-40F05849CEF88824.json) | Agricultural class. Federal mineral mapping covers 99.96103505726892% of lot 49034222301010000. |
| [Park four lots](FSE-6-MT-13EA6937E34E8E9D.json) | PAD-US covers 61.636299649464156% of the reconstructed lot union. The earlier site figure was 61.63897662100783%. |
| [Meagher](FSE-40-MT-9E932E6F128AC778.json) | The Montana layer covers 99.99974959117206%. Resolve easement restrictions before pursuing this site. |
| [Boundary](FSE-359-ID-5670D8949325050E.json) | One recorded block, class inconclusive. The current external screen reports no resort or club evidence. |

The other seven stay open. Six Utah sites and Ruby have an explicit
“owner not checked” resort result. Summit and two Morgan rows also lack
both clear routes in #411. Utah maps 51.428745833516295% of the
[Summit pair](UT-SUMMIT-PP-59--PP-67-A-X.json) under easement.
No positive resort or club match occurred. A match forces rejection.

## How to read the evidence

- Each site file contains the original parcel keys. Reuse individual lot
  records only on an exact parcel match. Recompute the map, route and
  travel data on changed layouts. No added-lot handoffs were available
  at the last fetch.
- Owner evidence joins the #422 class-only results to #411. Utah's
  categories, Nevada's public data and the Boundary record did not
  establish a specific class. Unknown counts remain null.
- The survey table contains 428 positive-area BLM second-division clips,
  including government lots. The 401 on the public GLO search prevents
  patent verification. Section-only references come from the #405
  extract. MLRS acquisitions, historic sales and USFS exchange polygons
  were intersected again. State exchange notices and trust records are
  partial. Recorder links identify where to check deeds. Mineral shares
  are the unrounded #405 lot measurements. Missing estate coverage in
  Nevada and Idaho stays null. Listing searches use the dated repository
  source inventory and a 250 m radius. Absence of a match leaves sale unknown.
- Compare layers independently. The amber map shows the largest measured
  layer, never the sum. Percentages use the parcel union in EPSG:5070.
  No statewide conservation layer was verified for Idaho or Nevada in
  the cited catalog searches. Both have NCED and PAD-US checks. Class
  labels come from agency categories or in-memory matching. No instrument
  terms were inferred. A zero applies only to the layers checked.
- The 612 crossings run from the outer road toward the site. Segment
  indices point to the original winter evidence with its agency citations.
  The 12 approaches sum to 148836.28809365598 m including shared stretches.
  Winter service is unknown over 148536.50687037135 m. Parcel, PAD-US fee,
  BLM surface and authorized MLRS road-case boundaries split each leg.
  Inconsistent land classes and gaps stay unknown. An empty case search
  only describes the queried index. No grant or road acceptance was proved.
  Ten sites already occur in the existing county drafts, including the
  #419 packets. Only Summit and Weber needed new drafts. Nothing was sent.
- Travel uses all seven #322 distance fields, checked against #411. The
  six rule-7 checks record source coverage even when the answer is unknown.
  The comparison uses the existing land screen without changing it.

## Rebuild

Use the project Python environment, Git objects for #411 and #422 and the
existing Montana, Idaho and Nevada PAD-US archives. Run from the repository
root with at least 5 GiB free. The scratch directory must be new. The two
comparison modules below are read unchanged from #411.

```sh
work=$(mktemp -d)
pin=cfb42d464bf3ba1a6468a6fbf7bc45dc3fa878d9
git show "$pin:scripts/snowrecon_lead_verdicts.py" > "$work/snowrecon_lead_verdicts.py"
git show "$pin:scripts/snowrecon_rule6.py" > "$work/rule6.py"
PYTHONPATH="$work:scripts" python scripts/snowrecon_top_leads.py "$work"
python -m pytest -q tests/test_top_leads.py
node --test tests/test_snowrecon_map.js
node tests/top_leads_browser.cjs
```

Disk log for this run, in GiB free, was 9.7 before collection, 9.1 after
the Utah download and 7.5 after verification on the shared volume.
Spatial query meter 182573725 bytes. Utah archive 31282788 bytes.
The small surface index and class-only responses are separately capped
at 256 KiB per site and 4 MiB per positive state overlay. No elevation
tiles or NRCS reads were required.
