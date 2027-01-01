# Run 154 evidence replay

The protocol and hashes were committed first on the original Run 153 head. After the parent restack the scope commit is c788d8787 and the base is 3cb14a7f3924425e42ad9e1be932b7985ea08d5a. The pinned files still match. The Stage 2 census was published at 76077a11a before native measurement. The scoped checker needs only the checkout.

## Reading the findings

- Each of the 174 replay rows has a cause and a separate outcome. Empty keys identify absent coverage. A null track count means the lift never reached the return test. Diagnostic lines are rejected pairs and cannot establish a route.
- The inherited profile diagnostic can lose a line when a side sample leaves the elevation grid. For three full-coverage blocks the same masked 3 m grid had finite heights at every Run 140 lattice endpoint. The difference between the highest and lowest is an upper bound on the gain of any pair. Each bound is below 80 m even before distance and pitch restrictions. The two points on the map are extrema only.
- The 20 fractional shortfalls include measured constraints on unresolved blocks. Three Tohoku diagnostics and the new Niigata test appear separately. DEM5A relief ranks only observed pixels. A blank estimate is unknown. The Hokkaido region field selects the inherited snow model.
- The 27 verified new municipalities used the pinned direct G02-22 v2 test. The regional Hokuriku diagnostic has no gate role. Each lot must cover half of at least one qualifying cell. The town ledger lists previously screened indices and their source, followed by smaller contacts with exact maximum cell fraction and mesh code. The only two remaining lots are in separate prefectures. The protected strip at 魚沼市 stayed in review. The full forest overlap at 西川町 stopped that lot independently of its national forest strip.
- The 193 B71 windows already include 50 m. The lane 7 ledger's reserved list is the Run 153 exclusion set supplied to B71. Its own cover is checked separately. No registry inquiry, private lookup plan or dossier was triggered.

## Local rebuild

Use the survey environment with Python, openpyxl, pyosmium and the original pinned caches and git objects. No cadastral network access is needed or permitted. Check free space first. Missing public layers can use the network. Stage the original pinned Geofabrik Tohoku extract in scratch as `tohoku.pbf` for byte-level replay. The cache partition determines the count of newly acquired keys.

```sh
df -h /
export PYTHONPATH=scripts SNOWRECON_SCRATCH=/tmp/sr154
python -c 'from snowrecon_r153_native import *; windows(); controls(); first(); inventory(); cells153(); sample()'
python scripts/snowrecon_r154_audit.py
python -c 'from snowrecon_r154_audit import resolve; resolve()'
python scripts/snowrecon_r154.py
python scripts/snowrecon_r154_belt.py
python scripts/snowrecon_r154_lots.py
python scripts/snowrecon_r154_land.py
python scripts/snowrecon_r154_census.py
python scripts/snowrecon_r154_native.py
python -c 'from snowrecon_r154_report import frontier; frontier()'
python -c 'from snowrecon_r154_native import new_details; new_details()'
python scripts/snowrecon_r154_report.py
python scripts/check_snowrecon_r154.py
```

Both road functions default to offline replay. Initial acquisition used the online argument with a common 300-key cap. Compare the restored source hashes to the published manifests before relying on a rerun.
