"""Freeze the entire B71 exclusion ledger plus Run 147 graph and backup contacts."""
from pathlib import Path
import hashlib
import json
import sys
from snowrecon_hok_b71_exclusions import PATH, read

PIN = "eb0a7a4d745667708097cd11426c5bce0cd8dd45"
FILE = Path("scripts/snowrecon_hok_b71_r2_scope.json")


def scope(path):
    ledger = read(path)
    prior = read(PATH)["lots"]
    assert len(prior) == 48249
    sets = {
        "graph": set(ledger["graph"]["ids"]),
        "held": set(ledger["excluded"]),
        "backup": {k for v in ledger["context"]["areas"].values() for k in v["contacts"]},
        "contacts": {k for v in ledger["closures"].values() for k in v["contacts"]},
    }
    return dict(head=PIN, sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                frozen=hashlib.sha256(PATH.read_bytes()).hexdigest(),
                lots={k: [name for name, ids in sets.items() if k in ids] for k in sorted(set.union(*sets.values()))})


if __name__ == "__main__":
    FILE.write_text(json.dumps(scope(sys.argv[1]), separators=(",", ":")) + "\n")
