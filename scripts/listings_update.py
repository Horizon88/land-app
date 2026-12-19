"""Serialize the final inventory merge and publish only fully enriched listings."""
import fcntl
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
def edit_listings(path, countries=None):
    """Lock a stable directory inode across read, enrichment and atomic replacement.

    `path` is docs/listings.json: the per-country shards behind it are read and
    written through scripts/shards.py. Any other listings.json (a test fixture)
    is edited as a plain file. With `countries`, only those countries' rows are
    loaded and yielded, and only their shards are replaced."""
    path = Path(path)
    store = shards.store_for(path)
    if store is not None:
        with store.locked():
            before = store.fingerprint()
            rows = store.load(countries)
            yield rows
            with tempfile.TemporaryDirectory(dir=path.parent, prefix=".listings-") as scratch:
                with enrich(rows, scratch).open() as f:
                    rows = json.load(f)
                # Also detect writers that don't participate in our advisory lock.
                if store.fingerprint() != before:
                    raise RuntimeError("Inventory changed during enrichment, refusing to overwrite it")
                store.save(rows, countries)
        return
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        with path.open() as source:
            original = version(os.fstat(source.fileno()))
            rows = json.load(source)
        want = None if countries is None else set(countries)
        mine = rows if want is None else [r for r in rows if r.get("cf") in want]
        yield mine
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".listings-") as scratch:
            if want is not None:
                mine = [r for r in rows if r.get("cf") not in want] + mine
            staged = enrich(mine, scratch)
            # Also detect writers that don't participate in our advisory lock.
            if version(path.stat()) != original:
                raise RuntimeError("Inventory changed during enrichment, refusing to overwrite it")
            os.replace(staged, path)
    finally:
        os.close(directory)
