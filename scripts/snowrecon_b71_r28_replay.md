# Honshu 28 offline replay

Run `python scripts/check_snowrecon_b71_r28.py` at the repository root. The checker uses the published evidence. For a local browser run with Playwright and Chrome installed, use `HONSHU_PIN=$(git rev-parse HEAD) node tests/test_snowrecon_b71_r28.cjs`. The browser serves the pinned path from the checkout and blocks external requests.

## Reading the ledger

The scope indexes original whole lots by town. The census held array follows that order. Its label array defines the three codes. Distances to the closest observed road are upper bounds. For 35 initial negative cases the whole-lot edge test also supplies a lower bound. Two fell back to unproven. The correction changes neither the positive corridors nor the pre-trial connected graph published at 75175ab3e.

For each town, feed the frozen graph enumerator the lot count followed by one row per permitted lot with its area and box from bounds, corridor flag (dist <= 1000), edge count and adjacency list. The filter adds native evidence to the same traversal. Rejections before hashing are encoded by these deterministic tests and counted by group size and first outcome. See the labels in the bounds product. Missing evidence remains unresolved.

Each town's decompressed binary stores the remaining combinations in traversal order. Each 53-byte record consists of five little-endian uint32 indices (one-based into census ids, zero padded), 32 union digest bytes and a byte for fresh (0), earlier or duplicate (1), or prior membership (2). Search rows and replays use zero-based record offsets. Read fresh rows by lot count then offset, Okura before Tsuruoka. The untested suffix remains queued. Inset rejects use no lift searches. Native coverage holds take precedence over measured failures. The former-town queue used no lift budget.

## Rebuilding with the original local inputs

Keep the original SnowRecon scratch and tile roots, including prior lanes and the pinned GSI responses. Do not repeat network acquisition. The path solver builds with clang++ -O3 -std=c++17 -dynamiclib as lane28/path.dylib, and the graph with clang++ -O3 -std=c++17 as lane28/graph. Use the snowrecon_b71_r28_ scripts in this order with the original scope, road and DEM receipts in place.

1. land, graph, edges, census
2. route, sites, queue, native, filter
3. hash and run, each with arguments 06365 06203
4. votes and gain separately per town
5. publish with argument bundle, then publish without arguments, then page

The publisher checks the final search prefix against the complete hash inventory, verifies protected archive fingerprints at bundle time and compares with the pinned Run 178 inputs. Only the page script installs this report.
