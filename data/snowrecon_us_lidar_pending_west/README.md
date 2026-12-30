# Western pending lidar review

## Idaho first

48 pending layouts form 15 connected sites. Eleven sites (44 layouts) have a lidar failure, one site (one layout) inherits a weakened return, and three sites (three layouts) lack complete usable elevation coverage.

The earlier Shoshone reference included an outside lot. A fresh 1 m check of 47N02E300200 + 47N02E304400 + 47N02E306100 produced 287.84230682759176 m above the floor, a private road connection and 4.48669403657522 days. Its intermediate return measured 96.022216796875 m, short by 53.977783203125 m. The #291 replay matched.

The Kootenai layout ASM-ID-EE6E217113BBA2B7 shares land with ASM-ID-C6A422C533A63781. The latter's measured return was 149.0162353515625 m, short by 0.9837646484375 m. Only the measured layout supports that exact figure. The site proposal is discretion only. The four-lot variant still needs its own route before any layout-specific decision.

## Other states

- Washington has 10 layouts at eight sites. One inherits a failure and seven lack complete coverage.
- Oregon has six layouts at one site. The only intersecting product for the representative was not cloud optimized.
- Nevada has two Carson sites. Both lack complete coverage. The cached Sierra calibration reproduced the original floors using 18 and 23 stations.
- Utah has four sites with incomplete coverage.

No newly confirmed sites went to due diligence. All original tiers remain unchanged.

## Scope and limitations

The input is #316's pass-to-pending set. Within each state, layouts connected by any common parcel form a single site, including transitive connections. Site keys list the union for coordination, never a proposed purchase. Each layout retains its own 10 m figures. A site's measured geometry, floor, routes and margins belong only to the cited representative. Even a failure cannot establish that every layout on that land fails.

For 12 sites we reused #315 measurements with all reference lots inside the site. Nine more had exhaustive coverage checks from #315. When two measurements matched one group both had the same verdict. The report records the alternate reference. Priority goes to an exact layout, then most shared lots, then fewer lots, then identifier. New checks start with the fewest lots and largest return. Seven #304 checks had previously stopped at a non-COG. We checked alternative catalog products for all seven plus the Oregon site.

The 1 m USGS windows use #315's 3 m analysis grid, with no hole filling. Eight of the nine new windows did not cover the full required footprint and gradient margin. A catalog footprint exists for every row. Missing usable data therefore keeps the 10 m decision visible and the #316 proposal pending. No service failure or byte-limit deferral occurred. Prior route evidence is copied with commit references and its gate decisions replayed offline.

## Replay

Run the following with an empty scratch directory and the cached Sierra weather inputs. The weather replay reads only local files.

    python scripts/snowrecon_lidar_pending_west.py "$SCRATCH"
    python -m pytest -q tests/test_snowrecon_lidar_pending_west.py
    node tests/lidar_pending_west_browser.cjs

The meter recorded 20,075,733 bytes against a 2 GiB cap. Disk started at 30,021,541,888 bytes free and the recorded minimum was 28,779,180,032 bytes, above the 5 GiB guard. No full elevation tiles were fetched.
