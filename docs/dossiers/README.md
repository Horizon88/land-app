# SnowRecon report navigation

From the repository root with pyproj, Node 22, Playwright and Chrome installed, run

```sh
python3 scripts/snowrecon_dossiers.py
node scripts/dossier_targets.mjs
node tests/snowrecon_dossiers.mjs
```

Set `DOSSIER_AUDIT` to a local JSON file path to export the page inventory, archive IDs and unmatched article numbers. Record numbers follow document order. The Utah 110 test opens Population to exercise every row, including those hidden by the default filter. The same survey can appear in multiple reports, and some articles are regional summaries or repeat calculations.

The Python script installs a relative viewer link, shared styles and a module in each report. Call its `install(page)` after writing new report HTML. The script extracts US survey locations from published fits, traces, boundaries and coverage windows. Keep the extract limited to public report IDs, labels and geometry. Never copy whole registry objects or free-form notes.

The Node script checks the live Plot Swipe catalog for existing cards. It also indexes complete US parcel sets across all extracted reports. County-qualified keys are retained, and conflicting localities suppress the unqualified match. The viewer resolves historical records on demand from the matching report and loads a batch containing the requested ID. These records stay outside the ranked lists. A survey point, corridor or coverage window cannot establish a parcel boundary. Unmatched records retain the report verdict and show a notice when the exact layout cannot be located.

The browser test uses the checked-out files and blocks external requests. It validates the relative links against the viewer catalog and report datasets, then opens representative links at 390 px and checks both Sweet Grass lot counts.
