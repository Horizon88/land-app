# Honshu survey replay

Use a private, empty SNOWRECON_SCRATCH and the shared cache. Keep the original
tiles, including authoritative empty responses. The report pins the public
responses and the trial ledger pins the native and road tiles. Restore the
cached responses under public/ by their manifest names with the manifest as
log.json. The fetch helper records attempts including errors. Do not re-request
missing imagery, declined terms or blocked resources. Keep source files private.
Run the following modules from scripts in the repository root with the lane 10
environment. The steps assume the pinned cache and no new downloads.

1. Follow snowrecon_b71_r10_replay.md for the public-coordinate archive path
   table, land layers, original exclusions, snow table and the Chubu and Tohoku
   OSM indexes. Use only the Honshu codes returned by r12_resume.priority().
   Link the seven restored A45 files into scratch. Retain the original lane 10
   census and ledger. The restore stage has already used the public-source budget.
2. Run snowrecon_b71_r12_resume.py, then snowrecon_b71_r12_alts.py and
   snowrecon_b71_r12_native.py altqueue. Shared edges, including accepted
   slivers, define the connected sets. At least one original lot stays in each
   swap. Growth stops at five. Run snowrecon_b71_r12_caps.py for the 103
   continuations. The first thousand votes are checked against the frozen ledger.
3. Run snowrecon_b71_r12_frontier.py in priority order. Restore keys17 and
   keys16 from the ledger's attempted lists first. Use the same cache snapshot
   and verify member and tile pins before comparing outcomes. Only Takayama
   needed the full remaining new native allocation. Later towns use existing
   tiles. Cached empty tiles give an unresolved void. Missing native coverage
   remains a hold. Longest hull chords supply extra witnesses, never rejections
   from unsuccessful sampling. No Honshu view metric exists. Equal bounds use
   smaller lot count then the frozen group order. Run snowrecon_b71_r12_native.py
   with resume followed immediately by each town code as one argument.
4. Rebuild the Uonuma network and numbered-lot cache with the lane 10 dossier
   extract and numbers functions using the original row as the group and its
   footprint for extract. Run snowrecon_b71_r12_zone.py and
   snowrecon_b71_r12_evidence.py. Run snowrecon_b71_r12_dossier.py for the
   minimal alternatives. Mapped routes use the directed graph with endpoint
   gaps separate. The regional graph can leave long journeys disconnected.
   Every A4 calculation uses cached native pixels and cached WorldCover only.
5. Run snowrecon_b71_r12_results.py verify publish, then run
   snowrecon_b71_r12_region.py 06322 for the pinned Tohoku road graph and
   snowrecon_b71_r12_north.py for the resort, overlap, route and exposure checks.
   Run snowrecon_b71_r12_neighbours.py for all qualifying footprints.
   Finally run snowrecon_b71_r12_report.py with the Run 160 census at eaa4d0f1b as its
   argument. The report retains the member hashes for branch-independent checks.
   Trial membership refers to the town's filtered whole-lot array. A repeated
   alternate in the frontier is measured once and flagged also. Additional
   subset tests have source shrink. Nishikawa uses the three shortest road
   distances among minimal, compact passing sets, with higher return breaking
   ties. Land-use checks use the pinned Yamagata A10, A13 and A12 layers.
   Missing imagery, urban planning data, winter records and forest discounts
   stay unresolved. Overlap width is the limiting diameter of an inward buffer
   on the clipped union, matching the 2.5 m radius eligibility test. Keep the original three-lot pass as primary,
   compare two alternatives and preserve the remaining comparisons in full.
   Run the scoped checker, browser tests for both lanes, Sweet Grass and Rule 10.

## Forest width correction after the frozen search

Use the same private scratch, pinned layers and complete tile cache. In order
run the scripts with prefix snowrecon_b71_r12_ and suffixes readmit, growth,
supplement, swaps, recheck and forest. This supplement needs no new tile or
other source requests. The first pass preserves the old array indices. The
growth step appends newly eligible lots in archive order so their neighbours
and all original trials remain addressable. The sidecar contains the mapping.

Revisit every previous protection, national and A45 stop in the 26 Honshu
municipalities. Clip and union separately by source. A source blocks only
when the union survives a 2.5 m inward buffer. Width uses 52 bisection steps
on buffer diameter. If an earlier stop clears, check both remaining sources
before admitting the lot. Each restored lot starts a connected search through
three members. Apply the original contributor, area and box bounds. Store
every surviving combination with its inset test or native outcome, keeping
unproved spans and missing coverage unresolved. Two cases also appear among
the new Uonuma swaps. Their native measurements are reused. Treat the
supplement and original census as separate counts. Recheck the surviving
expansion on the native grid, including the road, neighbours and Rule 10.

Run the scoped checker after the supplement and repeat the browser tests.
