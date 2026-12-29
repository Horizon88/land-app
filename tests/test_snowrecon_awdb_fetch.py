"""No live requests in these checks."""

from collections import Counter
from hashlib import sha256
import json
import subprocess
from unittest.mock import patch

import pytest
from scripts import snowrecon_awdb_fetch as fetch


def test_scope():
    assert Counter(fetch.targets().values()) == {
        "gap": 24,
        "control": 10,
        "ak_control": 51,
        "ak_gap": 27,
    }
    assert len(set(fetch.CONTROLS.values())) == 10
    assert all(
        key in fetch.targets()
        for key in ("549:NV:SNTL", "2170:NV:SNTL", "1190:MT:SNTL", "807:WY:SNTL")
    )
    workflow = (fetch.ROOT / ".github/workflows/awdb-fetch.yml").read_text()
    assert "on:\n  workflow_dispatch:\n\npermissions:\n  contents: read\n" in workflow
    assert "persist-credentials: false" in workflow
    assert "secrets" not in workflow and "git push" not in workflow


def test_request_and_manifest(tmp_path, monkeypatch):
    key = next(iter(fetch.CONTROLS))
    raw = json.dumps(
        [
            dict(
                stationTriplet=key,
                data=[dict(stationElement=dict(elementCode="SNWD"), values=[])],
            )
        ]
    ).encode()
    with pytest.raises(ValueError):
        fetch.validate(key, raw.replace(b"SNWD", b"WESD"))
    with pytest.raises(ValueError):
        fetch.validate("different", raw)
    for name, value in dict(
        REPOSITORY="Horizon88/land-app", RUN_ID="1", RUN_ATTEMPT="1", SHA="0" * 40
    ).items():
        monkeypatch.setenv("GITHUB_" + name, value)
    folder = tmp_path / "output"
    with patch.object(fetch, "targets", return_value={key: "control"}), patch.object(
        subprocess, "check_output", return_value=raw
    ) as request:
        fetch.main(folder)
    url = request.call_args.args[0][-1]
    assert url.startswith(fetch.URL + "?stationTriplets=" + key)
    assert "elements=SNWD&duration=DAILY&beginDate=1900-01-01&endDate=2026-06-30" in url
    assert (folder / fetch.filename(key)).read_bytes() == raw
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["entries"][key]["sha256"] == sha256(raw).hexdigest()
    assert manifest["run_url"].endswith("/runs/1/attempts/1")
    with patch.object(
        subprocess,
        "check_output",
        side_effect=subprocess.CalledProcessError(28, "curl"),
    ):
        assert fetch.request(key, tmp_path) == {"error": "curl_28"}
    assert not (tmp_path / fetch.filename(key)).exists()
