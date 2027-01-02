# Honshu 24 replay

The public product checker runs without private data. From the repository root run `python scripts/check_snowrecon_b71_r24.py`. The browser check is `node tests/test_snowrecon_b71_r24.cjs`. Set HONSHU_PIN to the full published SHA to exercise its URL against the local checkout. Set HONSHU_PHOTO_CACHE to the verified lane 21 image directory for offline image decoding.

## Cached reconstruction

This requires the earlier SnowRecon scratch inputs, especially the preserved climate table, N03, forest layers, Chubu route graph, DEM1A, public road keys and the 23 verified inventory files. The product does not contain cadastral source data. Use the lane 23 environment and a dedicated lane24 directory below SNOWRECON_SCRATCH. Never refresh the input cache during a replay.

Each name below is a suffix of `scripts/snowrecon_b71_r24_*.py`. The pair uses the recorded road, public document and forest range receipts. The road, flow and sources programs contain acquisition paths. Do not run those for a purely offline replay. Retain the pinned packet, or replay pair and flow with all range inputs present and network disabled.

1. Run cache, archive, snow and land. Run hash with arguments 15210 15225 15226 20583. Run history then census. Confirm the frozen group SHA before proceeding. Equivalent geometry can depend on GEOS and projection library versions.
2. Run bounds and rank. One status byte per group refers to the ordered labels in the report. Each group has five little-endian unsigned 16-bit indices, 32 raw digest bytes and one prior-status byte. Town starts and result row numbers are zero-based. Lot indices are one-based, with zeros as padding. The native bounds table uses the same lot order. Coordinates there are UTM 54N metres.
3. Run measure, report, cache, publish then page. Search order is fixed before batching by tile locality. The profile shortcut sorts valid pitch candidates by cross-slope, then checks actual inset containment. It can establish a cross-slope miss only. All other cases use the original fit test. The nearest misses replay the original native grid and Run 140 profiles. There were no lift fits to advance to CR-B in the fresh search.
4. The search ledger gives every tested member zero footprint credit because no route qualified. The 20 replay records separately show each lot’s metres on the failed attempt. Inspect missing tiles and void counts before interpreting a failed line as site-wide evidence. No absent sample is a negative terrain measurement.

Unresolved items are listed with the sources tried.
