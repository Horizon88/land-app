# Run 179 · offline terrain scheduling

Base #809 at 23ac82e2195f90d22d62b75a3d9b0a8e8d51f7bf. Freeze the
Run 168 corridor and G02-12 areas at 159.41 cm and 1,000 m. Use the
Run 167 municipal names joined to the pinned MOJ manifest by code and
digest. All seven archives below are absent from the six-ward cache.

| Code | Town |
| --- | --- |
| 01397 | 留寿都村 |
| 01233 | 伊達市 |
| 01401 | 共和町 |
| 01584 | 洞爺湖町 |
| 01407 | 仁木町 |
| 01409 | 赤井川村 |
| 01575 | 壮瞥町 |

01106 札幌市, 01459 美瑛町 and 01203 小樽市 have 0 live corridor
hectares each in Run 168. The first rehearsal after reopening would
be Run 167 control 01404 神恵内村, the smallest at 2,201,222 bytes.
Then restore 01397 first, followed by decreasing weighted hectares,
unweighted two-bound hectares, total live hectares and ascending code.

## Scheduling bounds only

Use cached GSI DEM1A in the full JIS cell plus its eight neighbours.
Use pinned cached coarse GSI only where no native pixels are available,
labelled “coarse, scheduling only”. Keep sources separate and retain
unknown coverage. No interpolation or fills. Record source tile hashes.
Test straight, void-free chords of 300–1,200 m with gain at least
80 m and mean angle 8–27 degrees. Use a regular native-centre sampling
lattice at about 20 m spacing for the endpoint survey. Report a witness
or the limiting figures on that lattice. Use the maximum connected
non-increasing drop on the full valid raster (eight neighbours, no
diagonal cutting through missing data, flats allowed), threshold 145 m.
No slope penalty is a veto. Neither bound is a lift or return design.
A cache miss is unknown. No site verdict or promotion.

Distance is WGS84 from the mesh centre to the nearest of the three
verified Niseko, Rusutsu and Furano anchors. Band b is floor(km/10).
Weight each dual-bound hectare by 1/(1+b). Reuse cached view evidence
only at its original point in the cell. No inferred view. Preserve
per-town area splits even for meshes on boundaries.

Zero downloads and no parcel search for Stage 1. Stages 2 and 3 are
“not run: gate closed” until 4 January 2027 JST, 72 hours after the
last retry and publisher reopening are all satisfied. Future combined
cap 1 GiB, 300 DEM1A keys, 100 road keys, two GSI workers, 80,000 searches.
No paid checks, no changes to original pins, earlier outcomes or criteria.
Any future census must deduplicate against Runs 139–178 and B71 lanes
1–11 before measurement. A sole road miss stays road review with the
actual distance and penalty, never a lead. Snow cannot be waived.
