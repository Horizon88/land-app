"""Offline check: clean_listings.py merges docs/foreign_notes.json instead of replacing it.

Runs the real script on a temp copy of scripts/ + docs/. Run python3 scripts/check_foreign_notes.py."""
import json, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "clean_listings.py"

def row(u, cf, lat, lon, note=None):
    r = {"u": u, "cf": cf, "rg": "", "lat": lat, "lon": lon, "usd": 100000, "m2": 1000, "r": 50}
    if note:
        r["foreign_note"] = note
    return r

ROWS = [row("https://x/th/1", "Thailand", 13.7, 100.5, "Thailand: new note"),
        row("https://x/it/1", "Italy", 46.5, 12.1, "Italy: note"),
        row("https://x/cy/1", "Cyprus", 34.9, 33.0)]   # already cleaned: no foreign_note

class ForeignNotesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        (root / "scripts").mkdir()
        (root / "docs").mkdir()
        shutil.copy(SCRIPT, root / "scripts" / SCRIPT.name)
        shutil.copy(SCRIPT.with_name("rank_listings.py"), root / "scripts")
        shutil.copy(SCRIPT.with_name("land_classes.py"), root / "scripts")
        shutil.copy(SCRIPT.with_name("th_distress_signals.py"), root / "scripts")
        shutil.copy(SCRIPT.with_name("shards.py"), root / "scripts")
        shutil.copy(SCRIPT.with_name("th_local_comps.py"), root / "scripts")
        (root / "scripts/geo").mkdir()
        shutil.copy(SCRIPT.parent / "geo/th_land.json", root / "scripts/geo")
        self.script = root / "scripts" / SCRIPT.name
        (root / "docs" / "listings.json").write_text(json.dumps(ROWS))
        self.notes = root / "docs" / "foreign_notes.json"
        self.listings = root / "docs" / "listings.json"

    def run_clean(self):
        subprocess.run([sys.executable, str(self.script)], check=True, capture_output=True)
        return json.loads(self.notes.read_text())

    def test_keeps_existing_and_adds_missing_countries(self):
        self.notes.write_text(json.dumps({"Cyprus": "Cyprus: old", "Georgia": "Georgia: old",
                                          "Thailand": "Thailand: old note"}, indent=1))
        notes = self.run_clean()
        self.assertEqual(notes["Cyprus"], "Cyprus: old")
        self.assertEqual(notes["Georgia"], "Georgia: old")
        self.assertEqual(notes["Thailand"], "Thailand: old note")
        self.assertEqual(notes["Italy"], "Italy: note")
        self.assertEqual(list(notes)[:3], ["Cyprus", "Georgia", "Thailand"])   # existing order kept
        self.assertFalse(any("foreign_note" in r for r in json.loads(self.listings.read_text())))
        # second run: rows no longer carry notes, so nothing may be lost
        self.assertEqual(self.run_clean(), notes)

    def test_missing_file(self):
        self.assertEqual(self.run_clean(), {"Thailand": "Thailand: new note", "Italy": "Italy: note"})

    def test_npa_cannot_seed_country_note(self):
        bam = dict(ROWS[0], rb="src:bam", npa=True, foreign_note="BAM NPA property")
        self.listings.write_text(json.dumps([bam, ROWS[1]]))
        self.assertEqual(self.run_clean(), {"Italy": "Italy: note"})

    def test_cleanup_tolerates_malformed_rank_inputs(self):
        self.listings.write_text(json.dumps([dict(ROWS[0], rb=42, price_drops=[None]), *ROWS[1:]]))
        self.run_clean()
        cleaned = json.loads(self.listings.read_text())
        self.assertEqual(len(cleaned), len(ROWS))
        self.assertNotIn("rb", cleaned[0])
        self.assertTrue(all("rank_score" in r for r in cleaned))

    def test_unreadable_file(self):
        self.notes.write_text("{not json")
        self.assertEqual(self.run_clean(), {"Thailand": "Thailand: new note", "Italy": "Italy: note"})

if __name__ == "__main__":
    unittest.main()
