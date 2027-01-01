"""Redact queries before publication and remove only the rank 96 scratch directory."""

import shutil
from unittest.mock import patch
from snowrecon_mt96 import D, W, base, save
import snowrecon_release104 as release

if __name__ == "__main__":
    assert W == base.meter.ROOT / ".west/mt96" and not W.is_symlink()
    with patch.object(release, "D", D):
        release.logs()
    before = shutil.disk_usage(W).free
    shutil.rmtree(W)
    save(
        D / "disk.json",
        dict(before=before, after=shutil.disk_usage(D).free, removed=not W.exists()),
    )
