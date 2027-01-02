# Hokkaido archive rehearsal · blocked at verification

Earliest retry is **not before 72 hours after the AIGID reopening notice**.
A planned end to maintenance is insufficient. No archive or forest requests
were made in Run 172.

The first discrepancy is zero verified ZIPs against one required. The
01404 control needs 2,201,222 bytes and the Run 167 SHA-256. There was
no size match for any of the nine verified controls in accessible home,
temporary, shared or local cache locations. Older extracted geometries
cannot validate an archive. The scratch copy, 1,119 whole lots, 914
in-zone lots, connected sets, deduplication, bounds and native replay
of 24306486 were therefore untested. Rehearsal ZIP storage was zero
bytes. End-to-end disk use is unknown.

## Offline verification only

From the repository root in the project Python environment, the first
command looks for Run 167 controls by exact size and digest. The second
checks the ten original target pins in order against local files only.
It prints no private paths or archive contents.

```sh
df -h /
export PYTHONPATH=scripts
python scripts/snowrecon_r172.py --check-cache "$HOME/.cache/snowrecon/moj"
python - <<'PY'
from pathlib import Path
from snowrecon_r169_fetch import pins
from snowrecon_r168_recover import matches
for pin in pins():
    name = pin["url"].split("/")[-1]
    f = Path.home() / ".cache/snowrecon/moj" / name
    ok = f.is_file() and matches(f, name, dict(size=pin["bytes"], sha256=pin["sha256"]))
    print(name[:5], "verified" if ok else "unresolved")
PY
```

The order is 01397, 01409, 01575, 01584, 01233, 01407, 01401,
01106, 01459 and 01203. The acquisition and census sequence is withheld
until the rehearsal succeeds. Keep original pins and shared caches intact.
