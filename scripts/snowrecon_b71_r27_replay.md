# Honshu 27 offline replay

Use the pinned lane 24 census, group table, native table, status bytes and terrain cache, plus the lane 25 search and lane 26 census. Stage 0 is commit e5877346c. The Yamagata census was published in 4186e9a91. No retrieval step is needed or allowed.

## Reading the ledger

The frozen group table uses the lane 24 format. A row number is zero-based across towns. Each group stores five one-based lot indexes padded with zeros, 32 bytes of union digest and a prior flag. The lane 24 census contains the town offsets and lot hashes. The lane 24 ledger maps one byte to each row.

1. Restrict to the 13 towns in the scope file. Already classified rows keep their prior label. The lane 24 bounds order is the status dictionary. Codes 3 and 5 indicate missing evidence. The lot bounds in the native table retain the areas, boxes and high and low samples for recomputing ceilings. Code 8 links to the original search.
2. Of the code 7 rows, first resolve the lane 25 results by row number. The lane 26 additions came from different corridor seeds. Compare their union digests as well. This leaves 859,064 distinct Uonuma candidates. None is the frozen pair.
3. The lane 27 compressed search stores ordered pairs of frozen row number and result. Remaining code 7 rows in these towns are untested at the cap. A span rejection uses no lift-search slot. A result records the first measured limit and a separate disposition. Missing keys or voids in any lot halo leave terrain coverage unresolved even if all sampled lines fail. No missing or filled elevation can support a lift. A zero in the role array means the corresponding lot gets no own-footprint credit. The frontier records instead give the metres of the unsuccessful line in each lot.
4. The 20 replay rows are ordered by relative excess for lines reaching the pitch or cross-slope gate, then union digest. Earlier gates have different units and remain in the ledger with their own figures. The road proof expands across nearby cached tiles until the distance to unseen edges cannot improve the witness. If a closer edge is unknown, only the upper bound is published.

## Running the checks

The public checker is `python scripts/check_snowrecon_b71_r27.py`. Use `HONSHU_PIN=$(git rev-parse HEAD) node tests/test_snowrecon_b71_r27.cjs` for locally routed commit URLs.

For a full reconstruction use the lane 24 environment and a dedicated lane27 directory under SNOWRECON_SCRATCH. Run the lane 27 scripts in scope, census, overlap, run, gain, replay, reduce, publish and page order. The overlap check uses the pinned Run 178 Git objects and verifies the common tuple digest back to Run 174. The rank uses the inherited bound diagonal and native relief. No view observation is available to break ties. Each trial uses the actual 10 m inset before profile testing. Grids are cached by source keys and exact extent. Near misses run through the independent native line reconstruction. The returns ledger joins each passing lift to all 16 native frames and its measured lift and return metres per lot. A reduction token hashes the sorted active lots and the original line. Each reduction holds the fixed lift and reruns the return until no unused lot remains or the line fails. The frozen pair terminates reduction without another trial. Distinct union hashes get separate cards. Within one union prefer connected terrain witnesses, then exact road proofs, distances rounded to a micrometre, higher median and finally token. The original precision remains in the ledger. A grid route does not establish safe access. The card includes native grade spikes and warns about upstream release terrain. No waiver or new pass. Run only the scoped page builder for dossier registration.

Unresolved items are listed with the sources tried.
