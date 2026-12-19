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


def version(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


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
    path = Path(path)
    store = shards.store_for(path)
    current = store.fingerprint if store else lambda: version(path.stat())
    with (store or shards.Store(path.parent)).locked():
        original = current()

        def check_unchanged():
            if current() != original:
                raise RuntimeError("Inventory changed during enrichment, refusing to overwrite it")

        yield check_unchanged


@contextmanager
def edit_listings(path, countries=None):
    """Enrich and publish just the requested countries, or the full inventory."""
    path = Path(path)
    with locked_listings(path) as check_unchanged:
        store = shards.store_for(path)
        want = None if countries is None else set(countries)
        if store:
            mine = store.load(want)
        else:
            rows = shards.read_json(path)
            mine = rows if want is None else [r for r in rows if r.get("cf") in want]
        yield mine
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".listings-") as scratch:
            if not store and want is not None:
                mine = [r for r in rows if r.get("cf") not in want] + mine
            staged = enrich(mine, scratch)
            if store:
                enriched = shards.read_json(staged)
                check_unchanged()
                store.save(enriched, want)
            else:
                check_unchanged()
                os.replace(staged, path)
