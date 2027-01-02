# Run 174 offline reproduction

Use the project environment with the existing Hokkaido caches, PYTHONPATH
including scripts, SNOWRECON_SCRATCH set to an empty private sr174 folder
and automatic workflows off. Run df before batches. There is no fetch step.
Run snowrecon_r174.py with maps, corpus, masks, roads and overlay in that
order. Start with an empty pickled dictionary named files for the inherited
offline loader. Compile scripts/snowrecon_r167_sets.cpp (C++17), pipe graph.txt
through it into sets.bin. Run snowrecon_r174_history.py then call its freeze().
The closed snapshot is #769. Keep the census before running the native
script with bounds, order, sweep and report.

IDs sort lexically. Graph adjacency and seeds are zero based. Reconstruct
graph.txt with one line per eligible lot, a seed bit and its sorted neighbours
separated by spaces. The enumerator emits five little-endian uint16 entries
per set, one based and padded at the end with zero. SHA-256 of this stream
is tupleSHA. unionSHA covers concatenated binary normalized geometry hashes.
State arrays are base64-encoded zlib streams of unsigned bytes, keyed by
zero-based stream position. Census tags name prior evidence and aliases.
A separate component flag excludes a graph walk which cannot connect
every member on one road-reaching component. No travel is inferred across
excised public land. Missing road coverage outside the observed corridor
is unknown. Road distances refer to the nearest cached public segment only.

The parcel catalog joins whole-lot hashes, published member geometry,
archive SHA fields and the source censuses. Prior membership evidence
includes connected Run 161 and Run 167 graphs, earlier indexed ledgers and
direct union digests. Legacy outlines without a matching municipal archive
pin are listed separately. External neighbours, title, winter access, sale,
valuation and resort affiliation remain unknown unless separately verified.
