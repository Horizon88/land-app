"""Offline regression checks for the Run 103 envelope report."""

import json
from pathlib import Path
import socket
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import snowrecon_capacity_new_sites as run
from check_snowrecon_capacity_new_sites import validate


def test_no_hosts():
    with run.offline():
        with pytest.raises(RuntimeError, match="offline"):
            socket.getaddrinfo("localhost", 80)
        with socket.socket() as client, pytest.raises(RuntimeError, match="offline"):
            client.connect(("localhost", 80))
        with pytest.raises(RuntimeError, match="offline"):
            subprocess.run(["curl", "localhost"])


def test_cache_only(tmp_path, monkeypatch):
    monkeypatch.setenv("SNOWRECON_MOJ_CACHE", str(tmp_path))
    pin = dict(url="archive.zip", sha256=run.sha(b"expected"))
    with run.offline():
        assert run.archive_path(pin) is None
        archive = tmp_path / pin["url"]
        archive.write_bytes(b"changed")
        assert run.archive_path(pin) is None
        archive.write_bytes(b"expected")
        assert run.archive_path(pin) == archive


def test_scratch_limit(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(run.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**31))
    with pytest.raises(ValueError, match="scratch"):
        run.guard(run.LIMIT + 1)
    monkeypatch.setattr(run.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**31 - 1))
    with pytest.raises(ValueError, match="free"):
        run.guard()


def test_tiers():
    with run.offline():
        report = run.inputs.cached_payload(run.inputs.CAPACITY_NEW_SITES)
        validate(report)
        site = next(iter(report["sites"].values()))
        site["tiers"][-1]["informational"] = False
        with pytest.raises(ValueError, match="tier label"):
            validate(report)


def test_book_baselines():
    # Independent comparison only. No capacity data imported from the book.
    sites = run.inputs.cached_payload(run.inputs.CAPACITY_NEW_SITES)["sites"]
    book = json.loads((run.inputs.ROOT / "docs/snowrecon_candidate_book.json").read_bytes())
    matched = set()
    for group in book["groups"]:
        pid = group["id"]
        if pid in sites:
            t = group["capacity"][0]
            matched.add(pid)
            for key in ("storm_days", "capacity_days"):
                assert t[key] == sites[pid]["tiers"][0][key]
    assert {k for k in sites if k.startswith("R93-") or k == "HB-035" or len(k) == 64} <= matched
