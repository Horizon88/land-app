"""Run the cleaner offline against a temporary copy of the country notes."""
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def test_scraped_notes_preserve_country_notes(tmp_path):
    scripts = tmp_path / "scripts"
    docs = tmp_path / "docs"
    scripts.mkdir()
    docs.mkdir()
    for name in ("clean_listings.py", "rank_listings.py", "land_classes.py", "th_local_comps.py", "th_distress_signals.py", "shards.py"):
        shutil.copy(ROOT / "scripts" / name, scripts)

    (scripts / "geo").mkdir()
    shutil.copy(ROOT / "scripts/geo/th_land.json", scripts / "geo")
    original = (ROOT / "docs" / "foreign_notes.json").read_bytes()
    notes = docs / "foreign_notes.json"
    notes.write_bytes(original)
    listings = docs / "listings.json"
    rows = [
        {"u": "https://example.org/bam", "cf": "Thailand", "lat": 13.7, "lon": 100.5,
         "usd": 100000, "rb": "src:bam", "npa": True, "npa_bank": "BAM",
         "foreign_note": "BAM NPA (repossessed) Thai property"},
        {"u": "https://example.org/it", "cf": "Italy", "lat": 45.0, "lon": 12.0,
         "usd": 120000, "rb": "src:portal", "foreign_note": "Listing-specific terms"},
    ]
    listings.write_text(json.dumps(rows))
    subprocess.run([sys.executable, str(scripts / "clean_listings.py")], check=True)

    assert json.loads(notes.read_bytes())["Thailand"] == json.loads(original)["Thailand"]
    assert notes.read_bytes() == original
    cleaned = json.loads(listings.read_text())
    assert {r["u"] for r in cleaned} == {r["u"] for r in rows}
    assert all("foreign_note" not in r for r in cleaned)
