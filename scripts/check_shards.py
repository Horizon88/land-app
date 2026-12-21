"""Offline checks for the per-country shard store (scripts/shards.py) and the migration.

Run: cd scripts && python3 check_shards.py
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import migrate_to_shards
import rank_listings as rk
import shards
from listings_update import edit_listings
from scrape_budget import RunDeadline

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("src:fazwaz-southth", "src:propertyhub-th", "src:suumo+ski", "src:snowrecon", "")


def row(i, cf="Thailand", src=None, **kw):
    rb = SOURCES[i % len(SOURCES)] if src is None else src
    r = {"u": f"https://example.test/{cf}/{i}", "cf": cf, "rg": f"R{i % 7}", "tp": "land",
         "usd": 50_000 + 37 * i, "m2": 1000 + i, "lat": 8 + (i % 100) / 1000, "lon": 98.3, "r": i % 90}
    if rb:
        r["rb"] = rb
    r.update(kw)
    return r


def by_src(rows):
    return Counter((r.get("rb") or "").split("+")[0] for r in rows)


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.docs = Path(tmp.name)
        (self.docs / "tax_tiers.json").write_text(json.dumps(
            {"countries": {"Thailand": {"tier": 1}, "Canada": {"tier": 2}, "Japan": {"tier": 1}}}))
        self.store = shards.Store(self.docs)
        env = patch.dict(os.environ, LAND_LISTINGS_MIRROR="1")
        env.start()
        self.addCleanup(env.stop)

    def shard_files(self):
        return sorted(re.sub(r"\.[a-f0-9]{64}\.json$", ".json", p.name)
                      for p in (self.docs / "shards").glob("*.json"))

    def bump(self, path):
        """Make `path` newer than the manifest whatever the clock resolution."""
        m = self.store.manifest_path.stat().st_mtime_ns
        os.utime(path, ns=(m + 10**9, m + 10**9))


class SlugAndSplit(unittest.TestCase):
    def test_slug(self):
        self.assertEqual(shards.slug("Costa Rica"), "costa_rica")
        self.assertEqual(shards.slug("Saint Barthélemy"), "saint_barthelemy")
        self.assertEqual(shards.slug("Côte d'Ivoire"), "cote_d_ivoire")
        self.assertEqual(shards.slug(None), "unknown")
        self.assertEqual(shards.slug(""), "unknown")

    def test_split_by_rows_keeps_order_and_limits(self):
        rows = [{"u": str(i)} for i in range(shards.MAX_ROWS * 2 + 1)]
        parts = shards.split_rows(rows)
        self.assertEqual([len(p) for p in parts], [shards.MAX_ROWS, shards.MAX_ROWS, 1])
        self.assertEqual([json.loads(l)["u"] for p in parts for l in p], [r["u"] for r in rows])

    def test_split_by_bytes(self):
        rows = [{"u": str(i), "pad": "x" * 1000} for i in range(50)]
        parts = shards.split_rows(rows, max_rows=10**6, max_bytes=10_000)
        self.assertGreater(len(parts), 1)
        for p in parts:
            self.assertLessEqual(len(shards.encode_part(p)), 10_000)
        self.assertEqual(sum(map(len, parts)), 50)

    def test_rows_exactly_at_the_byte_limit_split_instead_of_failing(self):
        rows = [{"pad": "x" * 300} for _ in range(3)]
        exact = len(shards.encode_part([shards.row_line(r) for r in rows]))
        self.assertEqual(shards.split_rows(rows, max_bytes=exact), [[shards.row_line(r) for r in rows]])
        for limit in range(exact - 400, exact):   # every boundary one byte short and below
            parts = shards.split_rows(rows, max_bytes=limit)
            self.assertGreater(len(parts), 1, limit)
            for p in parts:
                self.assertLessEqual(len(shards.encode_part(p)), limit, limit)
        with tempfile.TemporaryDirectory() as tmp:
            m = shards.Store(tmp, max_bytes=exact - 1).save([dict(r, cf="X") for r in rows])
            self.assertEqual([e["rows"] for e in m["shards"]], [2, 1])

    def test_one_oversized_row_still_gets_a_part(self):
        parts = shards.split_rows([{"pad": "x" * 500}, {"u": 1}], max_bytes=100)
        self.assertEqual([len(p) for p in parts], [1, 1])

    def test_encoded_part_is_json_one_row_per_line(self):
        data = shards.encode_part([shards.row_line({"a": 1}), shards.row_line({"b": "é"})]).decode()
        self.assertEqual(json.loads(data), [{"a": 1}, {"b": "é"}])
        self.assertEqual(data.count("\n"), 4)   # "[", two rows, "]"
        self.assertEqual(json.loads(shards.encode_part([])), [])


class StoreTest(Tmp):
    def test_more_than_25k_rows_split_into_numbered_parts(self):
        rows = [row(i) for i in range(25_001)] + [row(i, "Canada") for i in range(3)]
        m = self.store.save(rows)
        self.assertEqual(self.shard_files(), ["canada.json", "manifest.json", "thailand_01.json", "thailand_02.json"])
        th = [e for e in m["shards"] if e["cf"] == "Thailand"]
        self.assertEqual([e["rows"] for e in th], [25_000, 1])
        self.assertEqual(m["countries"]["Thailand"]["shards"], [e["path"] for e in th])
        loaded = self.store.load()
        self.assertEqual(len(loaded), 25_004)
        self.assertEqual([r["u"] for r in loaded if r["cf"] == "Thailand"], [r["u"] for r in rows[:25_001]])

    def test_corrupt_parts_never_fall_back_to_empty_inventory(self):
        import high_signal_scrape
        import th_portals_scrape
        m = self.store.save([row(0), row(1, "Canada")])
        path = self.docs / m["shards"][0]["path"]
        self.store.legacy.unlink()
        original = path.read_bytes()
        for bad in (None, b"[]", original.replace(b"Canada", b"Mexico"), b"{}"):
            with self.subTest(bad=bad):
                if bad is None:
                    path.unlink()
                else:
                    path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    high_signal_scrape.load(self.store.legacy)
                with self.assertRaises(SystemExit):
                    th_portals_scrape.load_json(self.store.legacy, list)
                with self.assertRaises(ValueError):
                    self.store.materialize()
                with self.assertRaises(ValueError):
                    self.store.save([row(5)])
                self.assertFalse(self.store.legacy.exists())
                self.assertEqual(m, self.store.manifest())

    def test_missing_manifest_entry_rejected(self):
        m = self.store.save([row(0), row(1, "Canada")])
        m["shards"].pop()
        self.store.manifest_path.write_text(json.dumps(m))
        with self.assertRaises(ValueError):
            shards.read_json(self.store.legacy, default=[])

    def test_missing_manifest_cannot_fall_back_to_the_mirror(self):
        self.store.save([row(0)])
        self.store.manifest_path.unlink()
        with self.assertRaises(ValueError):
            shards.read_json(self.store.legacy, default=[])

    def test_interrupted_second_part_keeps_previous_generation(self):
        store = shards.Store(self.docs, max_rows=1)
        original = [row(0), row(1)]
        m = store.save(original)
        write = shards._atomic_write
        def fail_second(path, data):
            if path.name.startswith("thailand_02."):
                raise OSError("interrupted")
            write(path, data)
        with patch.object(shards, "_atomic_write", fail_second), self.assertRaises(OSError):
            store.save(original[::-1])
        self.assertEqual(store.manifest(), m)
        self.assertEqual(store.load(), original)
        store.save(original[::-1])
        self.assertEqual(store.load(), original[::-1])
        self.assertEqual(len(self.shard_files()), 3)

    def test_manifest_contents(self):
        rows = [row(i) for i in range(30)] + [row(i, "Canada") for i in range(5)] + [row(i, "Nowhere") for i in range(2)]
        self.store.save(rows)
        m = json.loads((self.docs / "shards" / "manifest.json").read_text())
        self.assertEqual(m["schema"], "listings_shards_v1")
        self.assertEqual(m["total"], 37)
        self.assertEqual(m["tiers"], {"1": 30, "2": 7})          # unknown countries are tier 2
        self.assertEqual([e["cf"] for e in m["shards"]], ["Thailand", "Canada", "Nowhere"])   # biggest first
        self.assertEqual({cf: c["tier"] for cf, c in m["countries"].items()}, {"Thailand": 1, "Canada": 2, "Nowhere": 2})
        for e in m["shards"]:
            path = self.docs / e["path"]
            self.assertEqual(path.stat().st_size, e["bytes"])
            self.assertEqual(len(json.loads(path.read_text())), e["rows"])
            self.assertEqual(path.stat().st_mode & 0o777, 0o666 & ~shards._UMASK)
        self.assertEqual(m["bytes"], sum(e["bytes"] for e in m["shards"]))
        self.assertEqual(self.store.counts(), Counter({"Thailand": 30, "Canada": 5, "Nowhere": 2}))

    def test_manifest_is_deterministic(self):
        rows = [row(i) for i in range(10)] + [row(i, "Canada") for i in range(4)]
        self.store.save(rows)
        first = self.store.manifest_path.read_bytes()
        self.store.save(self.store.load())
        self.assertEqual(self.store.manifest_path.read_bytes(), first)

    def test_round_trip_and_zero_card_preservation_per_source(self):
        rows = [row(i) for i in range(400)] + [row(i, "Japan") for i in range(250)] + [row(i, None) for i in range(3)]
        small = shards.Store(self.docs, max_rows=37)
        small.save(rows)
        got = small.load()
        self.assertEqual(sorted(map(shards.row_line, got)), sorted(map(shards.row_line, rows)))
        self.assertEqual(by_src(got), by_src(rows))
        for cf in ("Thailand", "Japan", None):
            self.assertEqual(by_src(r for r in got if r.get("cf") == cf), by_src(r for r in rows if r.get("cf") == cf), cf)
        self.assertTrue(all(e["rows"] <= 37 for e in small.manifest()["shards"]))
        self.assertEqual(by_src(got)["src:snowrecon"], 130)    # priceless terrain rows survive too

    def test_partial_save_touches_only_its_countries(self):
        rows = [row(i) for i in range(20)] + [row(i, "Canada") for i in range(5)]
        self.store.save(rows)
        path = self.docs / self.store.manifest()["countries"]["Canada"]["shards"][0]
        canada = path.read_bytes()
        self.assertEqual(len(self.store.load(["Thailand"])), 20)
        self.store.save([row(i, src="src:new") for i in range(3)], countries=["Thailand"])
        self.assertEqual(path.read_bytes(), canada)
        got = self.store.load()
        self.assertEqual(Counter(r["cf"] for r in got), {"Thailand": 3, "Canada": 5})
        self.assertEqual(by_src(r for r in got if r["cf"] == "Canada"), by_src(rows[20:]))
        with self.assertRaises(ValueError):
            self.store.save([row(0, "Japan")], countries=["Thailand"])

    def test_shrinking_country_removes_stale_parts(self):
        small = shards.Store(self.docs, max_rows=10)
        small.save([row(i) for i in range(25)])
        self.assertEqual(self.shard_files(), ["manifest.json", "thailand_01.json", "thailand_02.json", "thailand_03.json"])
        small.save([row(i) for i in range(4)])
        self.assertEqual(self.shard_files(), ["manifest.json", "thailand.json"])
        small.save([row(i, "Canada") for i in range(2)])
        self.assertEqual(self.shard_files(), ["canada.json", "manifest.json"])

    def test_empty_save_refused(self):
        self.store.save([row(0)])
        with self.assertRaises(ValueError):
            self.store.save([])
        with self.assertRaises(ValueError):
            shards.write_json(self.docs / "listings.json", [])
        self.assertEqual(len(self.store.load()), 1)
        self.store.save([], allow_empty=True)
        self.assertEqual(self.store.load(), [])

    def test_slug_collision_gets_a_stable_suffix(self):
        self.store.save([row(0, "Côte"), row(1, "Cote")])
        names = self.shard_files()
        self.assertEqual(len(names), 3)
        self.store.save(self.store.load())
        self.assertEqual(self.shard_files(), names)


class BackwardCompat(Tmp):
    def test_no_manifest_reads_legacy_file(self):
        rows = [row(i) for i in range(5)]
        (self.docs / "listings.json").write_text(json.dumps(rows))
        self.assertEqual(self.store.source(), "legacy")
        self.assertEqual(self.store.load(), rows)
        self.assertIsNone(shards.store_for(self.docs / "listings.json"))   # plain file until migrated
        self.assertEqual(shards.read_json(self.docs / "listings.json"), rows)

    def test_mirror_kept_in_step_for_direct_readers(self):
        rows = [row(i) for i in range(8)] + [row(i, "Canada") for i in range(2)]
        self.store.save(rows)
        mirror = json.loads((self.docs / "listings.json").read_text())
        self.assertEqual(mirror, self.store.load())
        self.assertEqual(self.store.source(), "shards")
        self.store.save([row(0, "Canada", src="src:x")], countries=["Canada"])
        self.assertEqual(Counter(r["cf"] for r in json.loads((self.docs / "listings.json").read_text())),
                         {"Thailand": 8, "Canada": 1})

    def test_country_publish_survives_unrelated_direct_mirror_edit(self):
        italy, japan, added = row(1, "Italy"), row(2, "Japan"), row(3, "Italy")
        self.store.save([italy, japan])
        with patch("subprocess.run"):
            with edit_listings(self.store.legacy, {"Italy"}) as rows:
                rows.append(added)
        # Read the file directly. A full Store.load() would repair a stale copy.
        mirror = json.loads(self.store.legacy.read_bytes())
        next(r for r in mirror if r["cf"] == "Japan")["usd"] = 123
        self.store.legacy.write_text(json.dumps(mirror))
        self.bump(self.store.legacy)
        self.assertTrue(self.store.sync())
        self.assertEqual(self.store.read_parts(self.store.manifest()), [italy, added, dict(japan, usd=123)])

    def test_interrupted_mirror_replace_rejects_edit_of_old_generation(self):
        italy, japan, added = row(1, "Italy"), row(2, "Japan"), row(3, "Italy")
        self.store.save([italy, japan])
        replace = os.replace

        def interrupt(src, dst):
            if dst == self.store.legacy:
                raise SystemExit("deadline")
            replace(src, dst)

        with patch.object(os, "replace", side_effect=interrupt), self.assertRaises(SystemExit):
            self.store.save([italy, added], {"Italy"})
        self.assertFalse(list(self.docs.glob(".mirror-*")))
        self.store.legacy.write_text(json.dumps([italy, dict(japan, usd=123)]))
        self.bump(self.store.legacy)
        with self.assertRaises(shards.StaleInventory):
            self.store.sync()
        self.assertEqual(self.store.read_parts(self.store.manifest()), [italy, added, japan])

    def test_first_country_publish_interrupted_before_mirror_replace(self):
        italy, japan, added = row(1, "Italy"), row(2, "Japan"), row(3, "Italy")
        self.store.legacy.write_text(json.dumps([italy, japan]))
        self.store.dir.mkdir()  # country-scoped store, no manifest or mirror state yet
        replace = os.replace

        def interrupt(src, dst):
            if dst == self.store.legacy:
                raise RunDeadline("deadline")
            replace(src, dst)

        with patch("subprocess.run"), patch.object(os, "replace", side_effect=interrupt), \
                self.assertRaises(RunDeadline):
            with edit_listings(self.store.legacy, {"Italy"}) as rows:
                rows.append(added)
        self.assertEqual(self.store.read_parts(self.store.manifest()), [italy, added, japan])
        self.assertEqual(json.loads(self.store.legacy.read_bytes()), [italy, japan])
        self.store.legacy.write_text(json.dumps([italy, dict(japan, usd=123)]))
        self.bump(self.store.legacy)
        with self.assertRaises(shards.StaleInventory):
            self.store.sync()
        self.assertEqual(self.store.read_parts(self.store.manifest()), [italy, added, japan])

    def test_matching_mirror_recovers_after_state_write_failure(self):
        for countries in (None, {"Italy"}):
            with self.subTest(countries=countries):
                self.store.save([row(1, "Italy")])
                updated = [row(2, "Italy")]
                with patch.object(self.store, "_record_mirror", side_effect=OSError("disk full")), \
                        self.assertRaises(OSError):
                    self.store.save(updated, countries)
                self.assertEqual(json.loads(self.store.legacy.read_bytes()), updated)
                self.bump(self.store.legacy)
                with patch.object(self.store, "_write_state", side_effect=OSError("still full")):
                    self.assertEqual(self.store.load({"Italy"}), updated)
                    self.assertFalse(self.store._mirror_current())
                self.assertFalse(self.store.sync())
                self.assertTrue(self.store._mirror_current())
                before = self.store.fingerprint()
                self.assertEqual(self.store.load(), updated)
                self.assertEqual(self.store.materialize(), 1)
                self.assertEqual(self.store.fingerprint(), before)

    def test_empty_part_cannot_publish_a_trailing_comma(self):
        manifest = self.store.save([row(1, "Italy"), row(2, "Japan")])
        data = b"[]"
        path = "shards/japan." + hashlib.sha256(data).hexdigest() + ".json"
        (self.docs / path).write_bytes(data)
        manifest["shards"][1].update(path=path, bytes=len(data))
        manifest.update(shards._summary(manifest["shards"]))
        self.store.manifest_path.write_text(json.dumps(manifest))
        before = self.store.legacy.read_bytes()
        with self.assertRaisesRegex(ValueError, "invalid shard array"):
            self.store.save([row(3, "Italy")], {"Italy"})
        self.assertEqual(self.store.legacy.read_bytes(), before)

    def test_partial_mirror_staging_failure_keeps_previous_publication(self):
        original = [row(1, "Italy"), row(2, "Japan")]
        before = self.store.save(original)
        read = self.store._part_bytes

        def disk_full(entry):
            if list(self.docs.glob(".mirror-*")):
                raise OSError("disk full")
            return read(entry)

        with patch.object(self.store, "_part_bytes", side_effect=disk_full), self.assertRaises(OSError):
            self.store.save([row(3, "Italy")], {"Italy"})
        self.assertEqual(self.store.manifest(), before)
        self.assertEqual(json.loads(self.store.legacy.read_bytes()), original)
        self.assertFalse(list(self.docs.glob(".mirror-*")))

    def test_partial_mirror_multiple_parts_and_escaped_text(self):
        store = shards.Store(self.docs, max_rows=1)
        store.save([row(1, "Japan"), row(2, "Japan")])
        store.save([row(3, "Italy", desc="Città\n[brackets]"), row(4, "Italy")], {"Italy"})
        self.assertEqual(json.loads(store.legacy.read_bytes()), store.read_parts(store.manifest()))
        self.assertTrue(store._mirror_current())

    def test_direct_edit_of_legacy_copy_wins_and_folds_back(self):
        self.store.save([row(i) for i in range(8)])
        legacy = self.docs / "listings.json"
        legacy.write_text(json.dumps([row(i) for i in range(3)] + [row(9, "Japan")]))   # e.g. th_daily's Guard
        self.bump(legacy)
        self.assertEqual(self.store.source(), "legacy")
        self.assertEqual(len(self.store.load()), 4)
        self.assertTrue(self.store.sync())
        self.assertEqual(self.store.source(), "shards")
        self.assertEqual(Counter(r["cf"] for r in self.store.load()), {"Thailand": 3, "Japan": 1})
        self.assertFalse(self.store.sync())

    def test_pulled_shards_beat_a_stale_copy_and_refresh_it(self):
        self.store.save([row(i) for i in range(8)])
        legacy = self.docs / "listings.json"
        old = legacy.stat().st_mtime_ns
        # a git pull rewrites shards and manifest; the copy is now older than both
        other = shards.Store(self.docs)
        with patch.dict(os.environ, LAND_LISTINGS_MIRROR="0"):
            other.save([row(i) for i in range(2)])
        os.utime(legacy, ns=(old - 10**9, old - 10**9))
        self.assertEqual(self.store.source(), "shards")
        self.assertEqual(len(self.store.load()), 2)
        self.assertEqual(len(json.loads(legacy.read_text())), 2)   # refreshed for direct readers

    def test_fingerprint_ignores_our_own_refresh_of_the_copy(self):
        self.store.save([row(i) for i in range(3)])
        legacy = self.docs / "listings.json"
        before = self.store.fingerprint()
        legacy.unlink()                      # e.g. a git pull deleted the once-tracked file
        self.store.load()                    # refreshes the copy
        self.assertTrue(legacy.exists())
        self.assertEqual(self.store.fingerprint(), before)
        legacy.write_text("[]")
        self.bump(legacy)
        self.assertNotEqual(self.store.fingerprint(), before)

    def test_edit_listings_right_after_a_pull(self):
        self.store.save([row(i) for i in range(3)])
        (self.docs / "listings.json").unlink()
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)):
            with edit_listings(self.docs / "listings.json") as rows:
                rows.append(row(7))
        self.assertEqual(len(self.store.load()), 4)

    def test_mirror_can_be_switched_off(self):
        with patch.dict(os.environ, LAND_LISTINGS_MIRROR="0"):
            self.store.save([row(0)])
        self.assertFalse((self.docs / "listings.json").exists())

    def test_partial_save_after_direct_edit_keeps_the_edit(self):
        self.store.save([row(i) for i in range(5)] + [row(0, "Canada")])
        legacy = self.docs / "listings.json"
        legacy.write_text(json.dumps([row(i) for i in range(2)] + [row(0, "Canada")]))
        self.bump(legacy)
        self.store.save([row(0, "Canada"), row(1, "Canada")], countries=["Canada"])
        self.assertEqual(Counter(r["cf"] for r in self.store.load()), {"Thailand": 2, "Canada": 2})

    def test_dispatch_plain_files_and_store_paths(self):
        plain = self.docs / "other.json"
        shards.write_json(plain, [{"a": "é"}])
        self.assertEqual(plain.read_text(encoding="utf-8"), '[{"a":"é"}]')
        self.assertEqual(shards.read_json(self.docs / "missing.json", default=[]), [])
        with self.assertRaises(FileNotFoundError):
            shards.read_json(self.docs / "missing.json")
        self.store.save([row(0)])
        store = shards.store_for(self.docs / "listings.json")
        self.assertIsNotNone(store)
        self.assertEqual(store.docs, self.docs)
        shards.write_json(self.docs / "listings.json", [row(1), row(2, "Canada")])
        self.assertEqual(self.shard_files(), ["canada.json", "manifest.json", "thailand.json"])
        staged = self.docs / "staged.json"
        staged.write_text(json.dumps([row(3)]))
        shards.replace_file(staged, self.docs / "listings.json")
        self.assertFalse(staged.exists())
        self.assertEqual(self.shard_files(), ["manifest.json", "thailand.json"])

    def test_repo_inventory_path_maps_to_the_repo_store(self):
        self.assertIs(shards.store_for(ROOT / "docs" / "listings.json"), shards.STORE)
        self.assertIs(shards.store_for(ROOT / "scripts" / ".." / "docs" / "listings.json"), shards.STORE)
        self.assertIsNone(shards.store_for(ROOT / "docs" / "saved_plots.json"))

    def test_edit_listings_on_store(self):
        self.store.save([row(i) for i in range(4)] + [row(0, "Canada")])
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)):
            with edit_listings(self.docs / "listings.json") as rows:
                rows.append(row(9, src="src:added"))
            with edit_listings(self.docs / "listings.json", countries=["Canada"]) as rows:
                self.assertEqual([r["cf"] for r in rows], ["Canada"])
                rows.append(row(1, "Canada"))
        got = self.store.load()
        self.assertEqual(Counter(r["cf"] for r in got), {"Thailand": 5, "Canada": 2})
        self.assertEqual(by_src(got)["src:added"], 1)
        self.assertEqual(sorted(p.name for p in self.docs.iterdir() if p.name.startswith(".listings-")), [])

    def test_edit_listings_refuses_unlocked_writer(self):
        self.store.save([row(0)])
        legacy = self.docs / "listings.json"

        def meddle(*a, **kw):
            legacy.write_text(json.dumps([row(5)]))
            self.bump(legacy)
            return subprocess.CompletedProcess([], 0)
        with patch("subprocess.run", side_effect=meddle), self.assertRaises(RuntimeError):
            with edit_listings(legacy) as rows:
                rows.append(row(1))
        self.assertEqual([r["u"] for r in self.store.load()], [row(5)["u"]])

    def test_edit_listings_plain_file_unchanged(self):
        path = self.docs / "listings.json"
        path.write_text(json.dumps([row(0), row(0, "Canada")]))
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0)):
            with edit_listings(path, countries=["Canada"]) as rows:
                rows.append(row(1, "Canada"))
        self.assertFalse((self.docs / "shards").exists())
        self.assertEqual(Counter(r["cf"] for r in json.loads(path.read_text())), {"Thailand": 1, "Canada": 2})

    def test_write_ranked_writes_shards_and_preview(self):
        rows = [row(i, coast_km=0.2) for i in range(300)] + [row(i, "Canada", coast_km=0.2) for i in range(50)]
        self.store.save(rows)
        rk.write_ranked(rows, self.docs / "listings.json")
        preview = json.loads((self.docs / "top_picks.json").read_text())
        self.assertEqual(preview["total"], 350)
        self.assertEqual(preview["counts"], {"Thailand": 300, "Canada": 50})
        got = self.store.load()
        self.assertEqual(len(got), 350)
        self.assertTrue(all("rank_tier" in r for r in got))
        self.assertEqual(by_src(got), by_src(rows))


class ConcurrentPublication(Tmp):
    NEW = {"u": "https://example.test/new", "cf": "Thailand", "rg": "R", "tp": "land",
           "usd": 90_000, "m2": 2000, "lat": 8.05, "lon": 98.3, "r": 10}

    def published(self):
        return {p.name: p.read_bytes() for p in sorted(self.docs.rglob("*")) if p.is_file()}

    def test_stale_ranked_save_is_refused_before_any_file_changes(self):
        rows = [row(i, coast_km=0.2) for i in range(40)]
        rk.write_ranked([dict(r) for r in rows], self.store.legacy)
        expect = shards.version(self.store.legacy)
        self.store.save(rows + [self.NEW])        # a concurrent publisher wins the race
        before = self.published()
        with self.assertRaises(shards.StaleInventory):
            rk.write_ranked(rows, self.store.legacy, expect=expect)
        self.assertEqual(self.published(), before)
        # a direct edit of the legacy copy is a change too
        expect = shards.version(self.store.legacy)
        self.store.legacy.write_text(json.dumps(rows))
        self.bump(self.store.legacy)
        with self.assertRaises(shards.StaleInventory):
            rk.write_ranked(rows, self.store.legacy, expect=expect)
        self.assertEqual(json.loads(self.store.legacy.read_text()), rows)
        # plain files: the same refusal
        plain = self.docs / "plain" / "feed.json"
        plain.parent.mkdir()
        plain.write_text("[]")
        expect = shards.version(plain)
        plain.write_text("[1]")
        with self.assertRaises(shards.StaleInventory):
            rk.write_ranked(rows, plain, expect=expect)
        self.assertEqual(plain.read_text(), "[1]")

    def test_cleanup_holds_the_lock_so_a_concurrent_publication_survives(self):
        """Interleave a second publisher right after cleanup has read its input."""
        import runpy
        import shutil
        scripts = self.docs / "scripts"
        docs = self.docs / "docs"
        scripts.mkdir()
        docs.mkdir()
        shutil.copy(Path(__file__).with_name("clean_listings.py"), scripts)
        store = shards.Store(docs)
        rows = [dict(self.NEW, u=f"https://example.test/{i}", usd=50_000 + i) for i in range(20)]
        store.save(rows)
        writer = (f"import json, sys; sys.path.insert(0, {str(Path(__file__).parent)!r}); import shards\n"
                  f"st = shards.Store({str(docs)!r})\n"
                  "try:\n"
                  "    with st.locked(blocking=False): print('free', flush=True)\n"
                  "except BlockingIOError: print('blocked', flush=True)\n"
                  f"rows = st.load(); rows.append({self.NEW!r}); st.save(rows); print('saved', flush=True)\n")
        procs, real_read = [], shards.read_json

        def read_then_interleave(path, default=None):
            got = real_read(path, default)
            if Path(path).name == "listings.json" and not procs:
                p = subprocess.Popen([sys.executable, "-c", writer], stdout=subprocess.PIPE, text=True)
                procs.append((p, p.stdout.readline().strip()))
                if procs[0][1] == "free":
                    p.wait(timeout=60)     # the race the lock prevents: the write lands mid-cleanup
            return got

        try:
            with open(os.devnull, "w") as quiet, patch.object(shards, "read_json", read_then_interleave), \
                    patch.object(sys, "stderr", quiet):
                runpy.run_path(str(scripts / "clean_listings.py"))
        finally:
            for p, first in procs:
                if p.poll() is None and first != "blocked":
                    p.kill()
        p, first = procs[0]
        self.assertEqual(p.wait(timeout=60), 0)
        p.stdout.close()
        self.assertEqual(first, "blocked")
        got = store.load()
        self.assertEqual(sorted(r["u"] for r in got), sorted([r["u"] for r in rows] + [self.NEW["u"]]))
        self.assertTrue(all(r.get("code") for r in got if r["u"] != self.NEW["u"]))   # the cleaned rows


class ThaiDaily(Tmp):
    def commit(self):
        """Commit the inventory as it is now: the baseline a daily run compares with."""
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.test"]
        if not (self.docs / ".git").exists():
            subprocess.run(["git", "init", "-q"], cwd=self.docs, check=True)
            (self.docs / ".gitignore").write_text("/listings.json\n/.listings_mirror.json\n/reports/\n")
        subprocess.run(["git", "add", "-A"], cwd=self.docs, check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "baseline"], cwd=self.docs, check=True)

    def run_daily(self, offline, argv=("--skip-scrape",), scrape=None):
        import th_daily
        if not (self.docs / ".git").exists():
            self.commit()
        extra = {"scrape_and_merge": scrape} if scrape else {}
        with patch.multiple(th_daily, LIST=str(self.store.legacy), ROOT=str(self.docs),
                            OUT_DIR=str(self.docs / "reports"), MD=str(self.docs / "daily.md"),
                            LOG=str(self.docs / "log.json"), run=offline, **extra), \
                patch.object(th_daily.sys, "argv", ["th_daily.py", *argv]):
            th_daily.main()
        return json.loads((self.docs / "reports" / f"{th_daily.TODAY}.json").read_text())

    def test_skip_scrape_rerun_keeps_alerts_and_new_listings_from_the_committed_shards(self):
        import th_daily
        rows = [row(i, src="src:propertyhub-th", pressure=5, price_drops=[]) for i in range(60)]
        self.store.save(rows)
        self.commit()
        cut = {"date": th_daily.TODAY, "pct": 10}
        fresh = row(99, src="src:propertyhub-th", pressure=25, first_seen=th_daily.TODAY)

        def merged(name, *args, guard):
            if name == "propertyhub":   # the morning's merge: one 10% cut and one new listing
                now = self.store.load()
                now[0] = dict(now[0], price_drops=[cut], usd=int(now[0]["usd"] * 0.9))
                self.store.save(now + [fresh])
                guard.check(0.10)
            return {"step": name, "status": "ok", "scraped": 1, "held": 1}

        def offline(script, timeout):
            return True, 0, "offline"

        first = self.run_daily(offline, argv=(), scrape=merged)
        self.assertEqual([a["url"] for a in first["alerts"]], [rows[0]["u"]])
        self.assertEqual(first["alerts"][0]["change"], ["price cut 10%"])
        self.assertEqual([n["url"] for n in first["new"]], [fresh["u"]])
        # news added: the documented rerun rescoring the same, uncommitted rows
        again = self.run_daily(offline)
        self.assertEqual(again["alerts"], first["alerts"])
        self.assertEqual(again["new"], first["new"])
        # the working tree was refreshed and is not what is committed
        self.assertEqual(len(self.store.load()), 61)

    def test_rerun_without_a_readable_baseline_keeps_the_report(self):
        import th_daily
        self.store.save([row(i) for i in range(20)])
        self.commit()
        (self.docs / "reports").mkdir()
        report = self.docs / "reports" / f"{th_daily.TODAY}.json"
        report.write_text('{"alerts": ["kept"]}')
        manifest = subprocess.check_output(["git", "show", "HEAD:shards/manifest.json"], cwd=self.docs)
        part = json.loads(manifest)["shards"][0]["path"]
        subprocess.run(["git", "rm", "-q", "--cached", part], cwd=self.docs, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "x"],
                       cwd=self.docs, check=True)
        with self.assertRaisesRegex(SystemExit, "committed Thai baseline"):
            self.run_daily(lambda script, timeout: (True, 0, "offline"))
        self.assertEqual(report.read_text(), '{"alerts": ["kept"]}')

    def test_committed_baseline_reads_the_pre_migration_monolith(self):
        import th_daily
        rows = [row(i) for i in range(5)] + [row(0, "Japan")]
        self.store.legacy.write_text(json.dumps(rows))
        subprocess.run(["git", "init", "-q"], cwd=self.docs, check=True)
        subprocess.run(["git", "add", "listings.json"], cwd=self.docs, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "x"],
                       cwd=self.docs, check=True)
        with patch.multiple(th_daily, LIST=str(self.store.legacy), ROOT=str(self.docs)):
            self.assertEqual(sorted(th_daily.committed_thai()), sorted(r["u"] for r in rows[:5]))

    def test_failed_final_mirror_write_cannot_mask_manifest_loss(self):
        rows = [row(i, src="src:test") for i in range(100)]
        self.store.save(rows)

        def offline(script, timeout):
            if script == "th_pressure.py":
                with patch.object(self.store, "_write_mirror", side_effect=OSError("disk full")), \
                        self.assertRaises(OSError):
                    self.store.save(rows[:1])
                self.assertEqual(self.store.manifest()["total"], 1)
                self.assertEqual(json.loads(self.store.legacy.read_text()), rows)
                return False, 0, "disk full"
            return True, 0, "offline"

        self.run_daily(offline)
        self.assertEqual(self.store.read_parts(self.store.manifest()), rows)
        self.assertEqual(json.loads(self.store.legacy.read_text()), rows)
        self.assertIn("undone: listings went 100 -> 1", (self.docs / "daily.md").read_text())

    def test_failed_merge_checks_source_even_when_total_is_unchanged(self):
        import th_daily
        rows = [row(i, src="src:test" if i < 10 else "src:other") for i in range(100)]
        self.store.save(rows)
        tmp = self.docs / "scraped.json"

        def offline(script, timeout):
            if script == "scrape":
                tmp.write_text(json.dumps(rows[:10]))
                return True, 0, "offline"
            self.store.save([row(i, src="src:other") for i in range(100)], refresh_mirror=False)
            return False, 0, "interrupted"

        with patch.multiple(th_daily, LIST=str(self.store.legacy), run=offline):
            report = th_daily.scrape_and_merge("test", "scrape", "merge", tmp, "src:test")
        self.assertIn("src:test rows went 10 -> 0", report["note"])
        self.assertEqual(self.store.read_parts(self.store.manifest()), rows)

    def test_ranked_rollback_rebuilds_preview_from_accepted_rows(self):
        rows = [row(i, src="src:test", coast_km=0.2) for i in range(100)]
        self.store.save(rows)

        def offline(script, timeout):
            if script == "snapshot_history.py":
                rk.write_ranked([row(i, coast_km=0.2) for i in range(200, 270)], self.store.legacy)
                self.assertEqual(json.loads((self.docs / "top_picks.json").read_text())["total"], 70)
            return True, 0, "offline"

        self.run_daily(offline)
        self.assertEqual(self.store.read_parts(self.store.manifest()), rows)
        preview = json.loads((self.docs / "top_picks.json").read_text())
        self.assertTrue(preview["rows"])
        self.assertEqual(preview, rk.prepare_feeds([dict(r) for r in rows]))

    def test_fresh_checkout_syncs_guard_and_snowrecon_restores(self):
        rows = [row(i) for i in range(100)] + [row(101, "Japan", src="src:snowrecon")]
        self.store.save(rows)
        self.store.legacy.unlink()
        self.store.state_path.unlink()

        def offline(script, timeout):
            self.assertTrue(self.store.legacy.exists())
            if script == "clean_listings.py":
                # Small enough to pass the general guard, restored by the SnowRecon guard.
                self.store.save(rows[:-1])
            if script == "th_pressure.py":
                self.store.save(rows[:1])  # final step must be rolled back
            return True, 0, "offline"

        self.run_daily(offline)
        preview = json.loads((self.docs / "top_picks.json").read_text())
        self.assertEqual(preview["counts"], {"Thailand": 100, "Japan": 1})
        self.assertEqual(self.store.source(), "shards")
        self.assertEqual(self.store.read_parts(self.store.manifest()), rows)


class PreviewCap(unittest.TestCase):
    def test_cap_keeps_every_top_row_and_shares_the_rest(self):
        rows = []
        for cf, n in (("Big", 9000), ("Small", 40)):
            for i in range(n):
                rows.append({"u": f"{cf}{i}", "cf": cf, "rank_score": 50 + i % 40,
                             "rank_tier": "top" if i < 20 else "strong"})
        picked = rk.preview_rows(rows, limit=500)
        self.assertEqual(len(picked), 500)
        self.assertEqual(sum(r["rank_tier"] == "top" for r in picked), 40)
        self.assertEqual(sum(r["cf"] == "Small" for r in picked), 40)    # the small market keeps all of its rows
        self.assertEqual(picked, [r for r in rows if r in picked])       # feed order kept

    def test_too_many_top_rows_keep_a_floor_per_country(self):
        rows = [{"u": f"B{i}", "cf": "Big", "rank_score": 90, "rank_tier": "top"} for i in range(800)]
        rows += [{"u": f"S{i}", "cf": "Small", "rank_score": 10, "rank_tier": "top"} for i in range(30)]
        picked = rk.preview_rows(rows, limit=100)
        self.assertEqual(len(picked), 100)
        self.assertEqual(sum(r["cf"] == "Small" for r in picked), rk.COUNTRY_FLOOR)

    def test_under_the_cap_everything_ships(self):
        rows = [{"u": str(i), "cf": "X", "rank_score": i, "rank_tier": t}
                for i, t in enumerate(["top", "strong", "standard", "weak"] * 5)]
        self.assertEqual(len(rk.preview_rows(rows)), 10)


class Migration(Tmp):
    def test_migrates_verifies_and_is_idempotent(self):
        rows = [row(i, coast_km=0.3) for i in range(120)] + [row(i, "Canada") for i in range(30)] + \
               [row(i, "Japan", src="src:snowrecon", usd=0) for i in range(4)]
        (self.docs / "listings.json").write_text(json.dumps(rows))
        m = migrate_to_shards.main(["--no-git"], store=self.store)
        self.assertEqual(m["total"], 154)
        self.assertEqual(self.store.source(), "shards")
        self.assertEqual(by_src(self.store.load()), by_src(rows))
        self.assertTrue((self.docs / "top_picks.json").exists())
        again = migrate_to_shards.main(["--no-git"], store=self.store)
        self.assertEqual(again["total"], 154)
        migrate_to_shards.main(["--no-git", "--delete"], store=self.store)
        self.assertFalse((self.docs / "listings.json").exists())
        self.assertEqual(len(self.store.load()), 154)

    def test_digest_only_retry_keeps_interleaved_preview_identical(self):
        rows = [row(i, cf, coast_km=0.2) for i in range(30) for cf in ("Thailand", "Canada")]
        self.store.legacy.write_text(json.dumps(rows))
        migrate_to_shards.main(["--no-git", "--delete"], store=self.store)
        preview = self.docs / "top_picks.json"
        first = preview.read_bytes()
        migrate_to_shards.main(["--no-git"], store=self.store)
        self.assertEqual(preview.read_bytes(), first)

    def test_retry_rejects_a_self_consistent_mixed_snapshot(self):
        rows = [row(0), row(1)]
        self.store.legacy.write_text(json.dumps(rows))
        migrate_to_shards.main(["--no-git"], store=self.store)
        self.assertEqual(self.store.load(), rows)  # preview ranking must not mutate originals
        self.store.save([rows[1], rows[1]])
        with self.assertRaisesRegex(SystemExit, "differ"):
            migrate_to_shards.main(["--no-git"], store=self.store)

    def test_delete_retry_keeps_a_local_copy_edited_after_migration(self):
        rows = [row(0)]
        self.store.legacy.write_text(json.dumps(rows))
        migrate_to_shards.main(["--no-git"], store=self.store)
        edited = rows + [row(1)]
        self.store.legacy.write_text(json.dumps(edited))
        self.bump(self.store.legacy)
        self.assertEqual(self.store.load(), edited)
        preview = (self.docs / "top_picks.json").read_bytes()
        with self.assertRaisesRegex(SystemExit, "differs from the published shards"):
            migrate_to_shards.main(["--no-git", "--delete"], store=self.store)
        self.assertEqual(json.loads(self.store.legacy.read_text()), edited)
        self.assertEqual(self.store.load(), edited)
        self.assertEqual((self.docs / "top_picks.json").read_bytes(), preview)
        self.store.legacy.write_text("[{")   # an unreadable copy is kept too
        self.bump(self.store.legacy)
        with self.assertRaisesRegex(SystemExit, "differs"):
            migrate_to_shards.main(["--no-git", "--delete"], store=self.store)
        self.assertEqual(self.store.legacy.read_text(), "[{")

    def test_delete_retry_with_git_keeps_an_edited_copy(self):
        repo = self.docs / "repo"
        docs = repo / "docs"
        docs.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        store = shards.Store(docs)
        store.legacy.write_text(json.dumps([row(0)]))
        subprocess.run(["git", "add", "docs/listings.json"], cwd=repo, check=True)
        migrate_to_shards.main([], store=store)
        store.legacy.write_text(json.dumps([row(0), row(1)]))
        with self.assertRaisesRegex(SystemExit, "differs"):
            migrate_to_shards.main(["--delete"], store=store)
        self.assertEqual(len(json.loads(store.legacy.read_text())), 2)
        store.legacy.write_text(json.dumps([row(0)]))
        migrate_to_shards.main(["--delete"], store=store)
        self.assertFalse(store.legacy.exists())

    def test_failed_git_add_keeps_monolith_tracked(self):
        repo = self.docs / "repo"
        docs = repo / "docs"
        docs.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        store = shards.Store(docs)
        store.legacy.write_text(json.dumps([row(0)]))
        subprocess.run(["git", "add", "docs/listings.json"], cwd=repo, check=True)
        (repo / ".gitignore").write_text("docs/shards/\n")
        with self.assertRaisesRegex(SystemExit, "git add failed"):
            migrate_to_shards.main([], store=store)
        self.assertIn(b"docs/listings.json", subprocess.check_output(["git", "ls-files"], cwd=repo))

    def test_verify_catches_a_lost_row(self):
        rows = [row(i) for i in range(10)]
        self.store.save(rows)
        with self.assertRaises(SystemExit):
            migrate_to_shards.verify(self.store, rows + [row(99, src="src:gone")])

    def test_git_untracks_the_monolith(self):
        repo = self.docs / "repo"
        docs = repo / "docs"
        docs.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        store = shards.Store(docs)
        (docs / "listings.json").write_text(json.dumps([row(i) for i in range(6)]))
        subprocess.run(["git", "add", "docs/listings.json"], cwd=repo, check=True)
        migrate_to_shards.main([], store=store)
        tracked = subprocess.run(["git", "ls-files"], cwd=repo, capture_output=True, text=True).stdout.split()
        self.assertNotIn("docs/listings.json", tracked)
        self.assertIn("docs/shards/manifest.json", tracked)
        self.assertIn("docs/top_picks.json", tracked)
        self.assertTrue((docs / "listings.json").exists())      # kept on disk as the local copy


class RepoWiring(unittest.TestCase):
    def test_package_imports_share_one_store(self):
        subprocess.run([sys.executable, "-c",
                        "from scripts import global_distances, viewshed, rank_listings, shards; "
                        "assert global_distances.shards is viewshed.shards is rank_listings.shards is shards"],
                       cwd=ROOT, check=True)

    def test_gitignore(self):
        lines = (ROOT / ".gitignore").read_text().splitlines()
        self.assertIn("/docs/listings.json", lines)
        self.assertNotIn("/docs/top_picks.json", lines)

    def test_app_loads_manifest_and_falls_back(self):
        html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertIn("readJSON('shards/manifest.json')", html)
        self.assertIn("readJSON('listings.json')", html)
        self.assertIn("readJSON('top_picks.json')", html)

    def test_no_script_writes_the_monolith_directly(self):
        bad = []
        for path in sorted((ROOT / "scripts").glob("*.py")):
            if path.name.startswith("check_"):
                continue
            text = path.read_text(encoding="utf-8")
            if re.search(r"""json\.load\(open\(["'](?:[^"']*/)?docs/listings\.json["']\)\)""", text):
                bad.append(path.name)
        self.assertEqual(bad, [])

    def test_committed_shards_stay_under_github_limit(self):
        m = shards.STORE.manifest()
        if m is None:
            self.skipTest("repo not migrated yet")
        for e in m["shards"]:
            size = (ROOT / "docs" / e["path"]).stat().st_size
            self.assertLess(size, 50 * 2**20, e["path"])          # GitHub warns at 50 MiB, refuses at 100
            self.assertLessEqual(e["rows"], m["max_rows"])


if __name__ == "__main__":
    unittest.main()
