# Run 177 offline replay

Use the Run 174 private scratch layout in a new sr174 directory. Copy
files, state, graph167, roads, snow167, native167, sets.bin and keys167
from the frozen Run 176 replay. Use the project environment, PYTHONPATH
including scripts, SNOWRECON_SCRATCH set to this directory and the existing
shared GSI cache. The 359 receipts and PNGs live under ~/.cache/snowrecon/r177.
No network step is needed. Do not re-run acquisition.

Run each command in its own Python process. For batches 1 through 4 run
snowrecon_r177_native.py bounds N. For each batch with complete sets
above the relief screen (2 through 4), run snowrecon_r177_ceiling.py N
and snowrecon_r177_native.py sweep N. Run snowrecon_r177_native.py with
gaps 4 then inherited. Run snowrecon_r177_ceiling.py with held then stations.
Build with snowrecon_r177.py. Use check_snowrecon_r177.py --graph to
rebuild the tuple stream and queue from the committed graph.

## Reading the evidence

Join results to the zero-based Run 174 tuple stream. Member indices in
native and lowest are zero-based. The Run 176 ledger supplies exact inset
spans. Partial means at least one member key returned incomplete DEM1A
this run. No line judgement supersedes that hold. Native gaps include
voids in the 18 m halo. The 358 old gap records include the union's actual
valid fraction. All 21,965 additional gap records have a lift search.
The 47 with possible lines also have optimistic return bounds. None of
those bounds reaches 145 m. They remain unresolved.

For complete terrain, a full-gain witness on the original lattice suffices
only when the independent Run 174 bound excludes all returns. The witness
line count then refers only to the sampled subset. All 17 configurations
whose bound reached 145 m received the full lift lattice. Five missed
pitch or cross-slope. Each of the other twelve had one station. All 16
grids voted there, but both median drop and station snow missed. The 12
Otaru tuple variants reduce to one route lot, not 12 distinct discoveries.
The viewer draws only route lots. None of the unused land carries a gate.
A corridor miss also has an independent return exclusion in every case.
Road distances are to the nearest cached public segment. Winter access,
title, development and resort checks remain unresolved. No plot was
reported or picked. No photo search was required.

The frozen Honshu lane 25 scope is contained in the lane 24 census.
A second comparison against lane 25 head
3933aef0aa1994f6c96099934472a81d35b608d6 found no intersection between
14,679 Hokkaido lot hashes and either the report (386 distinct 64-hex
strings) or its decompressed search ledger (3,869).
