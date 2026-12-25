"""Snapshot and recover just the SnowRecon rows in a daily listings refresh."""
import argparse
import json
import math
import os
from pathlib import Path
import re

if __package__:
    from . import shards, check_snowrecon_privacy
else:
    import shards, check_snowrecon_privacy

ROOT = Path(__file__).resolve().parents[1]
LISTINGS = ROOT / "docs/listings.json"
DECKS = ROOT / "data/snowrecon_decks.json"


def snapshot():
    return Path(os.environ["RUNNER_TEMP"]) / "snowrecon-rows.json"


def selected(row):
    # Also catch rows whose merge lost the source tag.
    return str(row.get("rb", "")).startswith("src:snowrecon") or "snowrecon_id" in row


def inventory(rows):
    ids = {}
    for row in rows:
        pid = row.get("snowrecon_id")
        if not isinstance(pid, str) or not pid or pid in ids:
            raise ValueError("missing or duplicate SnowRecon ID")
        if any(not isinstance(row.get(k), str) or not row[k].strip()
               for k in ("name", "cf", "u", "code", "rb", "a", "desc", "tp")):
            raise ValueError("missing required SnowRecon field")
        if (not row["rb"].startswith("src:snowrecon")
                or any(type(row.get(k)) not in (int, float) or not abs(row[k]) <= limit
                       for k, limit in (("lat", 90), ("lon", 180)))
                or (row.get("deck") != "honshu" and
                    (type(row.get("r")) not in (float, int) or not math.isfinite(row["r"])))
                or any(row.get(k) is not None for k in ("usd", "upm", "lp"))
                or re.search("owner|lien|登記|所有者|根抵当", json.dumps(row, ensure_ascii=False), re.I)):
            raise ValueError("invalid SnowRecon listing")
        ids[pid] = (row["rb"], row["cf"], row.get("deck"))
    if not ids:
        raise ValueError("empty SnowRecon inventory")
    return ids


def save():
    saved = [(i, row) for i, row in enumerate(shards.read_json(LISTINGS)) if selected(row)]
    inventory(row for _, row in saved)
    snapshot().write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(saved)} SnowRecon rows")


def verify():
    previous = inventory(row for _, row in json.loads(snapshot().read_bytes()))
    current = inventory(row for row in shards.read_json(LISTINGS) if selected(row))
    decks = json.loads(DECKS.read_bytes()) if DECKS.exists() else {}
    retire = decks.get("retire", []) if isinstance(decks, dict) else []
    if not isinstance(retire, list):
        raise ValueError("invalid retirement list")
    if (previous.keys() - current.keys() - set(retire)
            or any(previous.get(pid) != identity for pid, identity in current.items())):
        raise ValueError("SnowRecon IDs or decks changed outside retirements")
    check_snowrecon_privacy.main()
    print(f"Verified {len(current)} SnowRecon rows")


def restore():
    saved = json.loads(snapshot().read_bytes())
    inventory(row for _, row in saved)
    rows = [row for row in shards.read_json(LISTINGS) if not selected(row)]
    for index, row in saved:
        rows.insert(index, row)
    shards.write_json(LISTINGS, rows)
    actual = {r["snowrecon_id"]: shards.row_line(r) for r in shards.read_json(LISTINGS) if selected(r)}
    if actual != {r["snowrecon_id"]: shards.row_line(r) for _, r in saved}:
        raise ValueError("SnowRecon restore failed")
    print("::warning::SnowRecon refresh failed. Restored the saved listings.")


if __name__ == "__main__":
    actions = {"save": save, "verify": verify, "restore": restore}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    actions[parser.parse_args().action]()
