"""Serialize the final inventory merge and publish only fully enriched listings."""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


def version(stat):
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


@contextmanager
def locked_listings(path):
    """Lock a stable directory inode across read, enrichment and atomic replacement."""
    path = Path(path)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        original = version(path.stat())

        def check_unchanged():
            if version(path.stat()) != original:
                raise RuntimeError("Inventory changed during enrichment, refusing to overwrite it")

        yield check_unchanged
    finally:
        os.close(directory)


@contextmanager
def edit_listings(path):
    path = Path(path)
    with locked_listings(path) as check_unchanged:
        with path.open() as source:
            rows = json.load(source)
        yield rows
        with tempfile.TemporaryDirectory(dir=path.parent, prefix=".listings-") as scratch:
            # The helper uses the basename to select compact JSON.
            staged = Path(scratch) / "listings.json"
            with staged.open("w") as f:
                json.dump(rows, f, ensure_ascii=False, separators=(",", ":"))
            helper = Path(__file__).with_name("global_distances.py")
            subprocess.run([sys.executable, str(helper), str(staged)], check=True)
            check_unchanged()
            os.replace(staged, path)
