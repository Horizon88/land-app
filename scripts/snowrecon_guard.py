"""Snapshot and recover just the SnowRecon rows in a daily listings refresh."""
import argparse
import json
import math
import os
from pathlib import Path
import re

if __package__:
    from . import shards, check_snowrecon_privacy, snowrecon_merge
else:
    import shards, check_snowrecon_privacy, snowrecon_merge

ROOT = Path(__file__).resolve().parents[1]
LISTINGS = ROOT / "docs/listings.json"
DECKS = ROOT / "data/snowrecon_decks.json"


def snapshot():
    return Path(os.environ["RUNNER_TEMP"]) / "snowrecon-rows.json"


def selected(row):
    tagged = shards.is_snowrecon(row)
    if not tagged and "snowrecon_id" in row:
        raise ValueError("SnowRecon row with snowrecon_id is missing the src:snowrecon rb tag")
    return tagged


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
                or (row.get("deck") not in ("honshu", "resort-belt", "hokkaido-batch") and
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


def consistent(repair=False):
    """Check authoritative rows and planner evidence before any view repair."""
    batch = ROOT / snowrecon_merge.inputs.BATCH
    if batch.exists():
        snowrecon_merge.inputs.check_batch(json.loads(batch.read_bytes()))
    store = shards.Store(LISTINGS.parent)
    with store.locked():
        manifest = store.manifest()
        if not manifest:
            count = snowrecon_merge.check_rows([r for r in store.load() if selected(r)])
        else:
            cards = store.snowrecon_rows(manifest, selected)
            count = snowrecon_merge.check_rows(cards)
        check_planners()
        if manifest:
            expected, data = shards.encode_view(cards)
            current = current_view(store, manifest, expected, data)
            if not current and repair:
                store.rebuild_view()
                current = current_view(store, store.manifest(), expected, data)
            if not current:
                raise SystemExit("Stale SnowRecon listing view or manifest")
    print(f"Consistent: {count} SnowRecon rows and planner evidence")


def current_view(store, manifest, expected, data):
    view = manifest.get("views", {}).get("snowrecon")
    if not isinstance(view, dict) or any(view.get(k) != expected[k]
                                        for k in ("rows", "bytes", "path", "sha256")):
        return False
    try:
        return store._part_bytes(view) == data
    except ValueError:  # Missing or damaged derived file.
        return False


def check_planners():
    errors = []
    snow = ROOT / "data/snowrecon_snowline.json"
    if snow.exists() or (ROOT / "docs/snowrecon_snowline.json").exists():
        expected = snowrecon_merge.snowline_rows(json.loads(snow.read_bytes()))
        actual = json.loads((ROOT / "docs/snowrecon_snowline.json").read_bytes())["rows"]
        errors.extend(snowrecon_merge.differences(actual, expected))
    public = ROOT / "data/snowrecon_publicland.json"
    if public.exists() or (ROOT / "docs/snowrecon_v2.json").exists():
        expected = {}
        for pid, evidence in json.loads(public.read_bytes())["plots"].items():
            fields = dict(evidence or {})
            expected[pid] = dict(track=fields.pop("track", None), public_land=fields or None)
        rows = json.loads((ROOT / "docs/snowrecon_v2.json").read_bytes())["rows"]
        actual = {r["snowrecon_id"]: {k: r[k] for k in ("track", "public_land") if k in r}
                  for r in rows}
        errors.extend(snowrecon_merge.differences(actual, expected))
    if errors:
        raise SystemExit("Stale SnowRecon planner evidence:\n" + "\n".join(errors))


def restore():
    saved = json.loads(snapshot().read_bytes())
    inventory(row for _, row in saved)
    # Recovery must remove damaged copies too, even if they lost their source tag.
    rows = [row for row in shards.read_json(LISTINGS)
            if not shards.is_snowrecon(row) and "snowrecon_id" not in row]
    for index, row in saved:
        rows.insert(index, row)
    shards.write_json(LISTINGS, rows)
    actual = {r["snowrecon_id"]: shards.row_line(r) for r in shards.read_json(LISTINGS) if selected(r)}
    if actual != {r["snowrecon_id"]: shards.row_line(r) for _, r in saved}:
        raise ValueError("SnowRecon restore failed")
    print("::warning::SnowRecon refresh failed. Restored the saved listings.")


if __name__ == "__main__":
    actions = {"save": save, "verify": verify, "restore": restore, "consistent": consistent}
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=actions)
    parser.add_argument("--repair", action="store_true", help="rebuild a stale view after consistency checks")
    args = parser.parse_args()
    if args.action == "consistent":
        consistent(args.repair)
    elif args.repair:
        parser.error("--repair requires consistent")
    else:
        actions[args.action]()
