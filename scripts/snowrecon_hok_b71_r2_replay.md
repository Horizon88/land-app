# Road-first Hokkaido survey replay

Use Python with the repository requirements and pyosmium, a C++17 compiler,
the same pinned municipal archives, access tables, OSM extract, six Copernicus
tiles and GSI cache roots as the first B71 survey. Set SNOWRECON_SCRATCH to
a dedicated empty directory and SNOWRECON_DEM_CACHE to the shared DEM tree.
Keep scratch outside the checkout. Never publish its municipal records.

- Run `python3 scripts/check_snowrecon_hok_b71_r2.py` for the CI checks with no local tiles.
- Run `python3 scripts/snowrecon_hok_b71_r2_report.py --native` to verify tile hashes, reconstruct whole lots and repeat every cover and the 20 road searches offline.
- Run the report with `--rebuild` to repeat all stages from cached sources.
  Only `--rebuild --fetch` enables new GSI keys. Use the original dedicated
  cache to preserve the recorded budget. Do not run competing downloads.
- Run `node tests/test_snowrecon_hok_b71_r2.cjs` with Playwright and Chrome
  and WebKit installed. The fixtures serve only local files.

The preregistered scope supplement references Run 147 at eb0a7a4d. Rebuild
it with the scope script and that commit's docs/snowrecon_r147.json as
argument. Compare byte for byte before any fresh survey.

## Reading the ledger

Triple IDs are zero-based offsets into triples, covers and profiles.
Rank lists these offsets in search order. The road comparison instead uses
the twenty greatest connected drops. Base, end and path are metres in
EPSG:32654. Point and published map layers use WGS84 longitude and latitude.
Run is the index where the gentler connection from the base reaches the
measured segment. Bound includes the endpoint interpolation halo. Native
profiles sample the same track and lift at z17 and confer no pass.

Lot indices reference sorted eligible hashes from the first B71 census.
Distances are OSM metres and zero-based ten-kilometre band. Contact holds
take precedence. Outside-only combinations were counted on the induced
graph. Incomplete is nested within queued. Cover blocked and unmapped
pairs are lift-corridor square metres and return-track metres. Unmapped
means outside the first survey's screened footprint inventory. It says
nothing about title or cadastral availability. Stop categories can overlap.
Found counts solutions at the searched depths before the four-cover cap.
Profiles marked uncached give the missing key count. Void coverage is
a fraction, not a terrain rejection. The full trial array preserves
alternate bases, votes and unrounded vertical figures.
