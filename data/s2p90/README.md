# S2-P · opt-in private return search

Import the shared extension as `import snowrecon_search_gate2_private as private`. The S2 file and its hash remain unchanged. No mode flag, global patch or fork is required by callers.

1. Work in the DEM's metre CRS. Subtract public layers before dissolving. For final lots use measured width and depth per source, e.g. `private.clip_lot(lot, {"pad": (fee, width, depth), "sma": (sma, w, d)})`. Missing measurements or either dimension above 5 m on a positive overlap require review. Cut even accepted overlaps. Do not grow the private footprint into public land.
2. Keep the full DEM covering `private.upper_extent(union)` for S3. Record `digest = private.source_hash(union)` for the exact clipped input and record upstream dataset provenance separately.
3. Iterate `private.paths(z, t, private=union, source_sha256=digest, min_drop=threshold)`. Same directed D8 and exact edge checks as S2. Only the private geometry constrains the graph. Neither the snow mask nor a floor clips the descent.
4. Pass the original DEM to `gate.upper(z, t, row["cells"][0], floor)` and use the existing shortlist. A public uphill rise may trigger an examination only. Apply unchanged lot, layout, native and land gates on the private site.

Run pytest on data/s2p90, data/gate76d/test_module.py, tests/test_search_gate2.py and tests/test_regate74.py. Run data/s2p90/calibrate90.py with scripts and data/gate76d on PYTHONPATH in the existing calibration environment. It uses the cached 10 m tile, matched footprint and native grids without downloads. The last line reproduces control.json. The return crosses two lots. Connected same-owner enumeration includes all three. The native layout is steep review only. Yellowstone Club sorts last.
