# Washington, Oregon and Nevada R2 dossiers

R2 is a scenario. R0 is unverified at all 14 sites. No live tier changes.

| State | Sites | One lot | Two lots | Would pass under R2 | Discretion only |
|---|---:|---:|---:|---:|---:|
| Washington | 12 | 6 | 6 | 11 | 1 |
| Oregon | 1 | 1 | 0 | 1 | 0 |
| Nevada | 1 | 1 | 0 | 1 | 0 |

The #225 Washington summary has 17 passing combinations in 11 distinct sites.
Skagit P51096 is a separate discretion case. Its return is 145.03322277918096 m,
4.96677722081904 m under 150 m. Only four Washington sites would pass under R1.
County-qualified shared parcels define a site, including transitive overlaps.
The dossier chooses the fewest lots first, breaking ties by road distance and ID.
Alternatives remain listed so they cannot be mistaken for independent sites.

The 14 full profiles include the entire measured intermediate return path.
The snow-supported vertical and capacity are separate measurements. All returns
reproduce the original 3DEP measurements exactly. A snowcat route can qualify
for transport when the narrower tracked vehicle grade limit fails. No road
distance confirms winter access. The Washington distances use published WSDOT
winter service geometry from the #249 query within a 30 km search. The Oregon
and Nevada fields are unknown. Wilderness uses state PAD-US designations,
including adjoining Idaho for Spokane.

Five R2 fits have only six stations. Removing any station makes the fit
unverified for WA-7 through WA-9, OR-1 and NV-1. A missing leave-one-out
spread does not imply stability. The SNODAS diagnostic uses exact coordinate
and parcel matches only, with extrapolations marked. Cell 300 in #279 uses
the grid centre for the snow fit. An accepted NRCS refit qualifying that cell
marks NV-1 superseded on rebuild and the shared deck hides it.

## Reproduction

Use the retained #225 WA lot and route checkpoints, TIGER 2025, PAD-US,
GHCN cache and USGS tiles or HTTP range reads. Use a fresh R2_WEST_WORK
directory for each input vintage. Until the upstream inputs land, fetch
#279 and the NRCS hand-off commits named in the builder. Run
`python scripts/snowrecon_r2_west.py` and
`python -m pytest -q tests/test_snowrecon_r2_west.py`.

The shared module is vendored from 27b4eb8c with a parity test. The shared
Plot Swipe shell owns the hash registration. Run `node tests/r2_west_browser.cjs`
with R2_SHELL_DOCS pointing at the shell checkout's docs directory before
integration. After integration the default reads the local shell.

Initial available disk was 8,829,140,992 bytes. Work paused when concurrent
disk use crossed the 5 GiB guard. At validation 6,215,053,312 bytes were free
and the scratch directory contained 6,101,730 bytes. Raster processing was
in memory.
