"""Serialize the final inventory merge and publish only fully enriched listings."""
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

try:
    from . import shards
except ImportError:
    import shards


def enrich(rows, scratch):
    """Run global_distances.py over `rows` in a staged file and return the enriched rows."""
    # The helper uses the basename to select compact JSON.
    staged = Path(scratch) / "listings.json"
    with staged.open("w") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
    helper = Path(__file__).with_name("global_distances.py")
    subprocess.run([sys.executable, str(helper), str(staged)], check=True)
    return staged


@contextmanager
def locked_listings(path):
    """Serialize publishers and detect changes from writers outside the lock."""
    with shards.locked(path):
        original = shards.version(path)  # None for a plain file that doesn't exist yet

        def check_unchanged():
            shards.check_version(path, original)

        yield check_unchanged


@contextmanager
def edit_listings(path, countries=None, *, create=False, refresh_mirror=True):
    """Enrich and publish listings. With create=True a missing plain file starts empty."""
    path = Path(path)
    if create and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    with locked_listings(path) as check_unchanged:
        store = shards.store_for(path)
        want = None if countries is None else set(countries)
        if store:
            mine = store.load(want)
        else:
            rows = shards.read_json(path, default=[] if create else None)
            mine = rows if want is None else [r for r in rows if r.get("cf") in want]
        yield mine
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".listings-") as scratch:
            if not store and want is not None:
                mine = [r for r in rows if r.get("cf") not in want] + mine
            staged = enrich(mine, scratch)
            if store:
                enriched = shards.read_json(staged)
                check_unchanged()
                # A full mirror rebuild reads every country and can dwarf a short crawl.
                # Keep directly edited legacy inventories synchronized on migration.
                store.save(enriched, want, refresh_mirror=refresh_mirror or store.source() == "legacy")
            else:
                check_unchanged()
                os.replace(staged, path)
