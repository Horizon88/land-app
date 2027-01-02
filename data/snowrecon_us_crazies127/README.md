# Crazies follow-up · 2027-01-02

Carbon is closed for this round. A remains report_ready_with_stated_unknowns. N1 remains road_reach_short (1,594.9275455761813 m). B fails return and capacity. No Carbon or benchmark parcel entered this queue.

## Evidence

- inventory.json preserves the 989 original #793 estimates and prior outcomes. selection.json applies the original complete-block, station and upper-terrain prefilter and records every eligible key in order. The two prior sets have 12 Crazies parent keys each. Excluding intersecting keys also removes repeats. excluded.json lists reserved lots.
- A block key is the set of crossed lots, as in #793. Ranks 268 and 321 share a group. Count them as two traces when reviewing the queue, never as two independent discoveries. rings.json records first-ring contacts from the cached search. verification.json records only whether complete in-memory comparisons agreed. No follow-on title research was triggered.
- boundary.json records public overlap width and depth per source and retained EPSG:5070 geometry. roles.json lists every tested combination and any omitted fragments. Only the component carrying the trace was fitted. Detached fragments at ranks 290 and 399 were excluded from both fit and map. Edge distance is a lower bound on the road gap, never evidence of access.
- native.json gives all 11 windows, 1 m sample comparisons, the #689 stop sweep, diagnostic routes and travel distances in km. The evaluator uses its standard 3 m working grid. Longest, closest reaching 150 m and longest within reach are distinct diagnostics. No within-reach drop reached 145 m even before checking the floor. The guard recomputes single-component subsets at the same stop. No added lot supplied missing capacity. Slope exposure is a terrain proxy only.
- requests.json and disk.json record the meter and tile lifecycle. The original rank 257 tile had no valid cells in the requested window (fallback.json). A cached Phase 3 product URL resolved it. The USGS project index supplied the rank 319 product after TNM timed out.
- rule10.json contains screening flags and operating-area controls. Indirect ownership, permits and subdivision status remain unresolved. No new plot was reported or picked. A failed photo request would remain unknown.

## Reproduction

From the repo root set PYTHONPATH=scripts and use the project Python environment. Run pytest on test_crazies127.py and run phone.cjs with Playwright and Chrome. report127.py rebuilds the installed page offline.

The manual collection sequence requires the shared MT source caches and git objects 5d16cd2c and 41f7f019. Use a fresh .west/crazies127 directory. Run run.py, desk.py, native127.py, fallback.py if needed, native127.py again, ownership.py, extensions.py, guard.py and export127.py. The fallback URLs and extensions are specific to this run. Refresh just the crazies127 dossier and targets from the shared builders before rebuilding the page. No scheduled collection. control.json is the final line of data/s2p90/calibrate90.py using a private working copy of the cached g74 inputs and read-only grid.
