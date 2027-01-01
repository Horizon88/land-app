"""Exercise the standalone guard without downloading any upstream inputs."""

import json
from pathlib import Path
import sys
from unittest.mock import patch

import pytest

with patch.object(
    sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]
):
    from check_snowrecon_privacy import check_dossiers


def test_published_dossiers():
    check_dossiers()


@pytest.mark.parametrize(
    "change",
    [
        {"owner": "redacted"},
        {"label": "Example Person"},
        {"label": "123 Example Street"},
        {"label": "氏名 · 12345"},
        {"geometry": {"type": "Point", "coordinates": [0, 0], "properties": {}}},
    ],
)
def test_reject_personal_fields_and_labels(tmp_path, change):
    row = dict(
        id="123",
        label="Survey window · 123",
        geometry=dict(type="Point", coordinates=[0, 0]),
    )
    (tmp_path / "us-test.json").write_text(json.dumps([{**row, **change}]))
    with pytest.raises(ValueError):
        check_dossiers(tmp_path)
