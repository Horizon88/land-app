# Run 178 offline replay

Start from #802 a5bcbb66102507d725056c7d6e5e22fd255e0a9f. Use a private
sr174 scratch directory as described in the Run 177 replay notes. Copy
only files, state, graph167, roads, snow167, native167, sets.bin and keys167
from that replay. Keep the original shared caches. No fetch step is needed.
The offline loader blocks socket connections and verifies the original pins.
Use the project environment with scripts on PYTHONPATH. Check df before
each batch and keep at least 5 GiB free.

Run each command separately from the repository root.

```
python scripts/snowrecon_r178_native.py bounds
python scripts/snowrecon_r178_native.py sweep 0 1 2 3 4
python scripts/snowrecon_r178_void.py
python scripts/snowrecon_r178_void.py chords
python scripts/snowrecon_r178_return.py 0 1 2 3 4
python scripts/snowrecon_r178.py
python scripts/check_snowrecon_r178.py --graph
```

The graph check needs only committed data and the C++ compiler. It rebuilds
the five-column tuple stream and checks the exact open index partition,
priority order, role limits, stations, thresholds, counts and navigation.
The report builder additionally repeats the first ten native measurements
in each shortlist and the real void control. The control derives probes
from row 123, column 197 on DEM1A 17/116764/48106 in tuple 265320.

## Ledger conventions

Join on the zero-based Run 174 tuple index. The frozen plan preserves each
cause, observed relief bound, member interior void counts and halo counts.
The relief upper bound uses the full valid halo range of permitted members.
The build requires at least one snow-eligible corridor mesh per tuple.
Giving every member the benefit of its extrema can only weaken a rejection.
No area credit is earned from this bound.

The result order is the actual priority order. The inside count uses native
pixel centres in the 10 m inset. Span is a component diameter after removal
of void polygons. Zero clearance records no positive clearance on an
otherwise eligible chord. Where an empty lift search coincides with a halo
void, the chord audit separates the absence of a geometric lattice chord
even before masking from a possible chord blocked by missing terrain.
None was blocked solely by voids.

The trial records finite endpoints, corridor and side-sample rejections
when those stages ran. Rejection counts are lines, not unique pixels.
Absent stages are untested. There were 39,783 primary lift searches,
142 outside-road diagnostics and 2,803 station evaluations on 843 tuples.
The outside record only diagnoses additional failures. Distances always
refer to the tested base and cached public segments. No road-only miss
survived. All 2,803 bases recorded 16 positive native drops. The return
solver reuses resampled heights only when source tile rectangle and all
four output extents match. It rebuilds the safe graph for each footprint,
rejects non-finite samples and checks the returned path against the voids.

The survey cards show two separate rankings. Twenty snow holds clear
the vertical gates and share one route-lot pair. They are ordered by
station deficit, base distance and index. The pre-registered twenty angle
misses follow, ranked by angular excess, base distance and index.
Footprint geometry is restricted to lots carrying the attempted line
or a return. No combination is promoted. Registry, winter access,
development, affiliation, assessed value and external neighbours remain
unknown. No new pick or report requires a summit photo.
