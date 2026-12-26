"""Serialize the final inventory merge and publish only fully enriched listings."""
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import Path

try:
    from . import shards
except ImportError:
    import shards

# Allow two cold-cache transfers plus time to build the distance indexes.
ENRICH_TIMEOUT = 600


def enrich(rows, scratch):
    """Run global_distances.py over `rows` in a staged file and return the enriched rows."""
    # The helper uses the basename to select compact JSON.
    staged = Path(scratch) / "listings.json"
    with staged.open("w") as f:
        json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
    helper = Path(__file__).with_name("global_distances.py")
    subprocess.run([sys.executable, str(helper), str(staged)], check=True, timeout=ENRICH_TIMEOUT)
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
def edit_listings(path, countries=None, *, create=False, publish=nullcontext()):
    """Enrich and publish listings. With create=True a missing plain file starts empty.

    Enter the optional publication context only after staging, so a scraper
    deadline can still interrupt lock acquisition and enrichment safely.
    """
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
            with publish:
                if store:
                    store.save(enriched, want)
                else:
                    os.replace(staged, path)
