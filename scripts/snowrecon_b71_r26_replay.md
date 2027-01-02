# Honshu 26

Run the offline publication checker with `python scripts/check_snowrecon_b71_r26.py`. The 390 px viewer test uses the committed files at the requested URL via local Playwright routing. Set HONSHU_PIN to the full commit and HONSHU_PHOTO_CACHE to the preserved lane 21 photo folder.

## Provenance and replay

The scope was committed at 9e8b7f266 and the census published at 242873d2f7c9d37515d6454097122f095de35643 before trials. Retain the original SNOWRECON_SCRATCH and DEM cache. Never fetch to recreate missing receipts. The sources, tiles and roads scripts document the completed acquisitions and require an explicit environment flag. Keep that flag unset for replay.

1. The scope script compares the protected cadastral manifest and rehashes the pinned files. The freeze script uses the 15 archived responses or failure receipts, including GSI imagery interpreted by visual inspection only.
2. The atlas uses the lane 24 snow table and municipality boundaries. The census inherits the same clipped, permitted footprints, adjacency, building and resort exclusions and missing-data holds. No newly cleared land. Sets with a prior corridor seed already occur in the frozen census. Expand from new seeds only, reject prior memberships and union hashes, and retain a separate exclusion record. The full prior ledger remains authoritative, including the deferred Uonuma rows.
3. Run the lane 26 run script with the archived initial output, acquired receipt and nine local DEM keys. It completes the 70 initially incomplete trials. The active belt has no view ranking evidence so that tie falls to fewer lots. No set reached return or capacity screening. A failed attempt earns no lot credit.
4. The replay script reconstructs the furthest 20 attempts using the same native lattice. The publish script checks all nearby road tiles, including later evidence outside the frozen census, and clips the distance interval at the nearest confirmed witness. Missing tiles inside that interval preclude an exact result. A 1 micrometre reporting tolerance ignores projection noise when counting changes. The scripts read the pinned Run 177 Git objects and compare hashes before publication.
5. The page script installs only this report and its targets. Preserve all other dossier entries. Run the checker and browser test again.
