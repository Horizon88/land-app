"""Check the Idaho shard and every download without loading terrain or station caches."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT):
    folder = root / "docs/snowrecon_us/r2-shadow"
    shard = json.loads((folder / "id.json").read_bytes())
    if not shard["shadow_only"] or len(shard["rows"]) != 13:
        raise ValueError("Incomplete Idaho diagnostics")
    for n, row in enumerate(shard["rows"], 1):
        path = f"data/snowrecon_us_r2_dossiers/ID-{n}.json"
        doc = json.loads((root / path).read_bytes())
        if row["dossier"] != path or doc != row["profile_data"]:
            raise ValueError("Idaho dossier differs from download")
        if (
            not row["shadow_only"]
            or not doc["shadow_only"]
            or re.search(
                r'"(?:tier|passed|[^"]*(?:owner|address|situs|mail|registry|deed|account)[^"]*)"\s*:',
                json.dumps(row),
                re.IGNORECASE,
            )
        ):
            raise ValueError("Unexpected Idaho field")
        if [p["id"] for p in doc["parcels"]] != row["parcels"] or not all(
            re.fullmatch("[A-Z0-9]{12,15}", key) for key in row["parcels"]
        ):
            raise ValueError("Unexpected Idaho parcel identifier")
        if any(
            set(p) != {"id", "county", "acres", "shadow_only"} for p in doc["parcels"]
        ):
            raise ValueError("Unexpected Idaho parcel field")
    print("Checked 13 Idaho R2 diagnostic cards and downloads")


if __name__ == "__main__":
    check()
