# Replaying the Hokkaido snow agreement survey

Use the project geospatial environment with the existing Run 112, 141–144 archives, station snapshots and tile caches. Use a clean, private scratch directory outside the checkout. Never publish scratch or parcel references.

```sh
export PYTHONPATH=scripts
export SNOWRECON_SCRATCH=/tmp/sr145
export SNOWRECON_DEM_CACHE=/tmp/bst125/dem
python scripts/check_snowrecon_r145.py
python scripts/check_snowrecon_r145.py --native
```

The offline check verifies both product stamps and the public digest. Native replay additionally verifies tile hashes, repeats the three terrain controls and five snow controls, and measures every displayed configuration from its geometry. It requires the Run 145 snapshots under ~/.cache/snowrecon/r145. The compact survey ledger can be inspected without those caches.

## Decoding a set

Read the census JSON. Sort the keys of lots whose stop is null. These are the zero-based indices for edges, bounds, envelopes and ledger groups. The groups function takes the adjacency list converted to a dictionary of sets. It enumerates each connected subset once. The smallest lot index in a tuple is its root. View the other indices in sorted order when looking up under, which records the exceptions where overlap reduces combined area below 30,000 m². The census lists widened additions separately. A tuple belongs there if any strict share is below 0.5.

For a queued set, a null envelope means insufficient continuous DEM coverage for the bound. Keep it unmeasured. Otherwise the maximum of the upper elevations minus the minimum of the lower elevations bounds all 16 grid drops from above. The halo covers the mean resampling footprint and interpolation support. A bound below 145 m rules out even discretion. The exact bound and gap are recoverable from the two extrema. Remaining sets absent from the measured ledger are unmeasured at the road budget. The next base required a complete 1,350 m road window of 49 keys with 21 missing and 13 left. Partial windows cannot establish the nearest road.

The ledger follows geographic distance. There were no exact distance ties. A lift stop includes its positive shortfall. A fitted station carries signed margins, positive for headroom. Each unique base is tried once within the 200-pair cap. The ten lowest sums of proportional deficits are drawn from configurations with all four measurements. Some share a base. None qualifies for discretion or the adjoining road-lot retry. The extra widened cells add no set reaching the return bound with complete coverage. No owner grouping, transaction advice or change to the live inventory follows.

## Full rebuild

1. Run `python scripts/snowrecon_r145.py` offline. Confirm the verified archive inventory, controls and census against the committed file before continuing.
2. Check disk and use `python scripts/snowrecon_r145_measure.py --prepare` for the bounded GSI run. This step allows GSI downloads. Its worker checkpoints are resumable with the same command without the prepare flag. The historical stopping point depends on the original local caches.
3. Run `python scripts/snowrecon_r145_report.py` offline. The report builder is specific to the zero-pass outcome. It stops on any pass or eligible road-only retry.
4. Run the checkers above and `node tests/test_snowrecon_r145.cjs`. Keep shared tiles and persistent pins. Remove only private Run 145 scratch.
