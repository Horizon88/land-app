# Honshu 21 replay

The starting worktree was clean at dd86fbbe5. Only Honshu survey cards
read the Honshu peak records. Cached names for Uonuma are limited to
the two retained Chubu shortlists from lane 20. No full extract was
restored. A fallback summit is a direction match, never a visibility claim.

## Local checks

Run from the repository root with the SnowRecon Python and browser dependencies.

```sh
python scripts/check_snowrecon_b71_r20.py
python scripts/check_snowrecon_b71_r21.py
python -m pytest -q tests/test_snowrecon_sweetgrass*.py tests/test_rule10_us34.py tests/test_edge102.py tests/test_search_gate2.py tests/test_gate2_private.py
node tests/test_rule10_us34.js
node tests/test_snowrecon_b71_r10.cjs
node tests/test_snowrecon_b71_r21.cjs
```

Set HONSHU_PHOTO_CACHE to the lane21 evidence directory to verify the
five image hashes and decode all five in each browser. Without
that directory the test checks the card, source and licence text offline.
No image bytes are in the products.

## Measurement

Use the same SnowRecon scratch and shared caches as lanes 15–20. No road
or terrain acquisition stage exists. Keep source requests disabled for replay.
The scripts below share the snowrecon_b71_r21_ prefix.

1. peaks.py traces native ascent, then checks the cached coarser grids.
   Named OSM natural=peak and natural=volcano nodes compete together.
   Endpoint tolerance is 10 m. The fallback ranks by published elevation
   where available, otherwise DEM. cards.py reads the saved Commons
   metadata, confirmed file hashes and published Sumon elevation.
2. land.py reconstructs all neighbours and applies #668 per lot. corridor.py
   indexes the original insets and nearest cached public segments. fit.py
   uses a shared 3 m masked grid aligned to the native search lattice.
   It tests only corridor starts, preserving all ends and checking every
   qualifying pair. No profile passed, so no CR-B or snow waiver was needed.
   routes.py proves each distinct closest valid start against unseen tile
   bounds. graph.py checks directed reachability from every valid start
   after blocking ski ways and the parcels they touch. The gaps are never
   treated as mapped roads or legal access.
3. void.py reconstructs the frozen order. Run its partials() function
   for incomplete key lists. The missing rectangles remain NaN, including
   in the profile and track checks. No successful route can be inferred
   outside the observed coverage. replay.py repeats the top 20 distinct
   measured misses and captures their location basis and travel figures.
4. report.py joins the local evidence and compares Run 172 at 79ff8355d.
   It requires that git object. page.py renders the public data through
   dossier navigation. The narrow Honshu registry uses the same geometry
   reader as lane 20. Do not run a global installer to replay the page.

Unresolved items are listed with the sources tried.
