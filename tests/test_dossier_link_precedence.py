"""Published parcel destinations must survive dossier regeneration."""

import json
from pathlib import Path


# Last published registry before Run 174. Pin both aliases and scoped keys.
PUBLISHED = {
    "03524006": ("us-mask70", "D-us-mask70-b62688e9592516e4"),
    "03524009": ("us-mask70", "D-us-mask70-d2d7c68732debffb"),
    "43159405101010000": ("us-audit82", "D-us-audit82-86d7a57aac6b8b4c"),
    "43159405101010000+43169529101010000+43169532101010000": ("us-audit82", "D-us-audit82-6c8a6bd56c07e04f"),
    "43159405101010000+43169532101010000": ("us-audit82", "D-us-audit82-558747238171c4fa"),
    "43159405101010000+43159406101010000+43159408101010000": ("us-audit82", "D-us-audit82-4e3a7e03303ea0fc"),
    "13146728201010000": ("us-park77", "D-us-park77-e1945f0686cbeb52"),
    "13146728201010000+13146728201020000": ("us-park77", "D-us-park77-1911f62d66dda81a"),
    "160040001": ("us-ut117", "D-us-ut117-B04-1"),
    "170910035": ("us-ut117", "D-us-ut117-B05-1"),
    "UT|Weber|160040001": ("us-ut117", "D-us-ut117-B04-1"),
    "UT|Weber|160010004+160040001": ("us-ut117", "D-us-ut117-B04-2"),
    "160010004+160040001": ("us-ut117", "D-us-ut117-B04-2"),
    "UT|Weber|170910035": ("us-ut117", "D-us-ut117-B05-1"),
    "UT|Weber|170910027+170910035": ("us-ut117", "D-us-ut117-B05-2"),
    "170910027+170910035": ("us-ut117", "D-us-ut117-B05-2"),
    "UT|020010016": ("us-ut117", "D-us-ut117-B12"),
    "020010016": ("us-ut117", "D-us-ut117-B12"),
    "49018220101050000": ("us-corners118", "D-us-corners118-f45a2b493122d7ef"),
    "32052829403040104": ("us-corners118", "D-us-corners118-6d5e06cea61dd11d"),
    "49018126401016000": ("us-corners118", "D-us-corners118-b6e5f15053247b0b"),
    "47169902301010000": ("us-corners118", "D-us-corners118-14d5eb036edb6698"),
    "49018219201010000": ("us-corners118", "D-us-corners118-2449c20629ca9663"),
    "18049620101010000+18049621201010000+18049628101010000": ("us-mt119", "D-us-mt119-7e7103d3d8394ffd"),
    "18049620101010000+18049628101010000+18049629101010000": ("us-mt119", "D-us-mt119-f2a120963e64c574"),
}


# The Ends123 and Residue124 branch snapshots predate the #764 resolution.
AUDIT82_LINKS = {
    key: ["dossier-" + source, plot]
    for key, (source, plot) in PUBLISHED.items()
    if source == "us-audit82"
}


def test_published_parcel_links():
    root = Path(__file__).resolve().parents[1] / "docs" / "dossiers"
    parcels = json.loads((root / "targets.json").read_text())["parcels"]
    for key, (source, plot) in PUBLISHED.items():
        assert parcels[key] == ["dossier-" + source, plot]
        rows = json.loads((root / (source + ".json")).read_text())
        assert any(f"D-{source}-{row['id']}" == plot for row in rows)
