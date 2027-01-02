"""Published parcel destinations must survive dossier regeneration."""

import json
from pathlib import Path


def test_published_parcel_links():
    root = Path(__file__).resolve().parents[1] / "docs" / "dossiers"
    parcels = json.loads((root / "targets.json").read_text())["parcels"]
    expected = {
        "03524006": "D-us-mask70-b62688e9592516e4",
        "03524009": "D-us-mask70-d2d7c68732debffb",
        "43159405101010000": "D-us-audit82-86d7a57aac6b8b4c",
        "43159405101010000+43169529101010000+43169532101010000": "D-us-audit82-6c8a6bd56c07e04f",
        "43159405101010000+43169532101010000": "D-us-audit82-558747238171c4fa",
        "43159405101010000+43159406101010000+43159408101010000": "D-us-audit82-4e3a7e03303ea0fc",
        "13146728201010000": "D-us-park77-e1945f0686cbeb52",
        "13146728201010000+13146728201020000": "D-us-park77-1911f62d66dda81a",
    }
    for key, plot in expected.items():
        source, record = plot[2:].rsplit("-", 1)
        assert parcels[key] == ["dossier-" + source, plot]
        rows = json.loads((root / (source + ".json")).read_text())
        assert any(str(row["id"]) == record for row in rows)
