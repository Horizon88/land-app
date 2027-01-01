# Honshu 17 replay

Use the same lane 15 geometry cache and lane 16 inputs as #714. The
offline acceptance path only needs the repository. Run
`python3 scripts/check_snowrecon_b71_r17.py` and
`node tests/test_snowrecon_b71_r17.cjs`. The standalone page regenerates
from the published JSON with `python3 scripts/snowrecon_b71_r17_page.py`.

For a measurement replay use the inherited SnowRecon Python environment,
SNOWRECON_SCRATCH and SNOWRECON_DEM_CACHE. Keep the original lane17
request ledgers and pinned responses with the local cache. Never retry
a refused source. No downloads are needed to check the published product.
Use scripts/snowrecon_b71_r17_ with each Python suffix below.

1. roads.py pinned the missing base first and expanded around all starts.
   extend.py widened the secondary and older searches to a 4 km disc.
   Use finalOther and extended for distances. Earlier square searches
   record demand only. Cached reruns cannot reconstruct acquisition order
   from tile presence. Preserve the published roadLog, logs and nativeLog.
2. replay.py, site.py select, then site.py reproduce the Aomori comparison
   and dossier. The network uses snowrecon_b71_r15_context.py 02321.
   land.py and route.py audit boundaries and access. Public receipts use
   the names, URLs and hashes in public. The four Nishimeya checks are
   outside the site municipality. The guide is the back receipt, row 21.
3. queue.py 850, flow.py, queue.py 1165 was the acquisition sequence.
   Use queue.py offline on the frozen cache, then native.py, caps.py and
   void.py. Search the original permitted components only. No policy flags
   are changed. Additional responses outside the prefix came from the
   catchment. Missing tiles never imply absent roads or safe terrain.
4. Reproduce controls with snowrecon_b71_r14_controls.py and
   snowrecon_b71_r16_groups.py. Run report.py baseline, report.py, then
   page.py. The baseline takes the registered Run 166 method and member
   set from git objects e9de514d4 and d2b87b7d4. The checker uses the
   published hashes directly, including on shallow checkouts.
