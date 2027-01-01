# Run 150 · Akaigawa access replay

Only configuration 3555227 is under review. The two alternatives use the same three lots. The normal road test uses straight distance to classified GSI geometry. Network length, terrain grade, clearance, winter operation and legal rights answer different questions. The graph follows shared OSM node IDs, directions and access tags in a regional extract. It does not model turn restrictions. The last connection to the common GSI endpoint and the first connection from each base have no road credit. A cadastral gap can occur anywhere along the route, independently of those connections.

Run the offline ledger check with `python scripts/check_snowrecon_r150.py`. Add `--native` to replay all twelve A4 targets from the published lines, cached DEM1A and pinned WorldCover ranges. The native run can fetch missing terrain with at most two workers. Each reaching release is counted once. Length uses the union of the reached target cell footprints. Two release cells touch each terminal at its boundary with negligible linear intersection. Tree exclusion is a sensitivity only.

For a complete geometry rebuild use the Run 149 environment, original cached inputs, openpyxl, a full checkout including 9d52cbbd and a private scratch directory. Check available disk first. Use the existing shared terrain cache. Do not refresh the public source log or download cadastral material.

```sh
umask 077
export PYTHONPATH=scripts
export SNOWRECON_SCRATCH="$(mktemp -d)"
python -c 'import snowrecon_r149 as s; s.parse("01409")'
python scripts/snowrecon_r150.py
python scripts/snowrecon_r150_routes.py
python scripts/snowrecon_r150_a4.py
python scripts/snowrecon_r150_land.py
python scripts/snowrecon_r150_report.py
```

The source module documents the original collection. The report retains published metadata when no source scratch exists. Failed requests and unreadable documents do not establish the absence of a road. Mapped buildings are measured on the parcels, not necessarily on the line. The B71 frozen membership confirms that the site and contacts were reserved. The intersection test refers to active census candidates. The cost file stays outside Git and contains scenario totals only. Remove the private scratch directory after verification.

Run the cross-branch audit with `python scripts/check_snowrecon_r150.py --lane4` after fetching #597 history. The original census at a90d8aac is byte-identical to de88b9ee in review. Block 10556 belongs to that original census only. The 23 shared parcels are crossing evidence on both routes. B71 retains candidate search responsibility and rebuilt the topology after reserving all 52 parcels. The new intersection at 0beb1cbc is empty.
