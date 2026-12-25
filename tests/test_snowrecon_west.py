"""Run the western publisher against synthetic scans in a disposable checkout."""
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from shapely.geometry import box, mapping

from scripts import snowrecon_west as west


class WesternBuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.docs = root / "docs"
        self.lines = self.docs / "snowrecon_neighbors"
        self.lines.mkdir(parents=True)
        self.metrics = self.docs / "snowrecon_v2.json"
        self.plots = self.docs / "snowrecon_plots.geojson"
        self.plots.write_text('{"features":[]}')
        (self.docs / "snowrecon_parcels.geojson").write_text('{"features":[]}')
        (self.lines / "RN-01.geojson").write_text("legacy")
        self.scan = root / "scan"
        (self.scan / "scripts").mkdir(parents=True)
        (self.scan / "scripts/common.py").write_text("SOURCES = {}")
        (self.scan / "cache/snotel").mkdir(parents=True)
        (self.scan / "cache/snotel/1_OR_SNTL.json").write_text('[{"data":[]}]')
        self.model = root / "model"
        self.model.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        self.addCleanup(sys.path.__setitem__, slice(None), sys.path[:])
        modules = dict(terrain=SimpleNamespace(measure=lambda *args: {}),
                       storms=SimpleNamespace(measure=lambda st: {"mean_days": 1}),
                       score=SimpleNamespace(cfg={"floor_m": {}}, capacity=lambda t, z: {}))
        for mock in (patch.dict(sys.modules, modules), patch.object(west, "DOCS", self.docs),
                     patch.object(west.polygons, "listings", return_value={}),
                     patch.object(west, "matched", return_value={}),
                     patch.object(west, "neighbors", self.neighbors)):
            mock.start()
            self.addCleanup(mock.stop)
        self.orid = [self.candidate(i, (i-1) % 3) for i in range(1, 41)]
        self.ruby = [self.candidate(i, 3) for i in range(1, 19)]
        self.version = 1
        self.omit = None
        self.build()
        self.version = 2

    def candidate(self, rank, area):
        x, y = -118 + rank * .02, 42 + area
        geom = box(x-.003, y-.003, x+.003, y+.003)
        p = dict(status="pass", window=list(west.AREAS)[area], rank=rank,
                 parcel_id=f"fixture-{area}-{rank}", lat=y, lon=x,
                 area_ha=west.polygons.area_m2(geom, y)/10000, state="NV" if area == 3 else "OR",
                 snotel_station="(1:OR:SNTL)", road_dist_m=120, pod_ha=1, pod_n_to_e_share=1,
                 track_tag="private-only", score_100=10, run_drop_m=100,
                 pct_15_25=10, tbar_candidate=False, snotel_median_refill_interval_days=1)
        return dict(type="Feature", properties=p, geometry=mapping(geom))

    def neighbors(self, scan, area, plots, sources, cache, stage):
        for pid, poly in plots:
            if pid == self.omit:
                continue
            line = list(poly.buffer(.001 * self.version).exterior.coords)
            ft = west.polygons.feature(dict(type="MultiLineString", coordinates=[line]), {"forest": False})
            (stage / self.lines.name / (pid + ".geojson")).write_text(json.dumps(
                dict(type="FeatureCollection", features=[ft])))

    def build(self):
        for name, features in [("eastern_oregon_idaho", self.orid), ("ruby_mountains_nv", self.ruby)]:
            (self.scan / (name + "_candidates.geojson")).write_text(json.dumps(dict(features=features)))
        west.build(self.scan, self.model)

    def snapshot(self):
        return {p.relative_to(self.docs): p.read_bytes() for p in self.docs.rglob("*") if p.is_file()}

    def assert_rejected(self):
        before = self.snapshot()
        with self.assertRaises(ValueError):
            self.build()
        self.assertTrue(self.snapshot() == before)

    def test_three_passes_per_area_cannot_replace_full_scan(self):
        self.orid, self.ruby = self.orid[:9], self.ruby[:3]
        self.assert_rejected()

    def test_duplicate_ids_at_full_count(self):
        self.ruby[1]["properties"]["rank"] = 1
        self.assert_rejected()

    def test_missing_staged_neighbor(self):
        self.omit = "RUBY-002"
        self.assert_rejected()

    def test_rank_swap_cannot_move_a_saved_note(self):
        def annotated_plot():
            notes = {"RUBY-001": "check access"}
            return [(notes[pid], ft["geometry"]) for ft in west.read(self.plots)["features"]
                    if (pid := ft["properties"]["id"]) in notes]
        original = annotated_plot()
        self.assertEqual(len(original), 1)
        self.ruby[0]["properties"]["rank"], self.ruby[1]["properties"]["rank"] = 2, 1
        self.assert_rejected()
        self.assertEqual(annotated_plot(), original)

    def test_extra_ruby_passes_are_not_truncated(self):
        self.ruby.extend(self.candidate(i, 3) for i in [19, 20])
        self.build()
        self.assertEqual(len(west.read(self.metrics)["rows"]), 60)
        self.assertTrue((self.lines / "RUBY-020.geojson").exists())

    def test_late_publication_error_restores_files_and_removes_new_neighbors(self):
        self.ruby.append(self.candidate(19, 3))
        (self.lines / "ORID-099.geojson").write_text("stale")
        before = self.snapshot()
        replace = Path.replace

        def fail_metrics(src, dst):
            if Path(dst) == self.metrics:
                raise OSError("metrics failed")
            replace(src, dst)

        with patch.object(Path, "replace", fail_metrics), self.assertRaisesRegex(OSError, "metrics failed"):
            self.build()
        self.assertTrue(self.snapshot() == before)

    def test_prune_error_restores_already_pruned_files_and_bundle(self):
        for rank in (98, 99):
            (self.lines / f"ORID-{rank:03}.geojson").write_text("stale")
        before = self.snapshot()
        replace = Path.replace
        removed = []

        def fail_second_prune(src, dst):
            if src.parent == self.lines:
                if removed:
                    raise OSError("prune failed")
                removed.append(src)
            replace(src, dst)

        with patch.object(Path, "replace", fail_second_prune), self.assertRaisesRegex(OSError, "prune failed"):
            self.build()
        self.assertTrue(self.snapshot() == before)

    def test_capacity_is_the_same_object_used_for_points(self):
        model = sys.modules["score"]
        model.cfg.update(drop_m=150, connected_ac=12)
        terrain = sys.modules["terrain"]
        terrain.measure = lambda *args: dict(coverage=1, base_m=2000, route_drop_m=200, connected_ac=20)
        cap = {"ac_per_day": 3.2, "days_without_refill": 5.25}
        model.capacity = lambda t, z: cap
        calls = []

        def points(t, road, supplied, bonus, core, storm):
            self.assertIs(supplied, cap)
            calls.append(supplied)
            return {"fixture": 77.25}

        model.points = points
        with patch.object(west, "federal_term", return_value=0):
            self.build()
        rows = west.read(self.metrics)["rows"]
        self.assertEqual(len(calls), len(rows))
        for row in rows:
            self.assertEqual((row["score"], row["capacity"], row["capacity_days"]), (77.25, 3.2, 5.25))

    def test_missing_station_and_no_days_conversion(self):
        def missing(station):
            raise FileNotFoundError(station)

        x = dict(station="missing", terrain={}, storm_days=10)
        cap = west.station_capacity(x, None, SimpleNamespace(measure=missing), {})
        self.assertEqual(west.capacity_fields(cap), {"capacity": None})
        self.assertEqual(west.capacity_fields({"ac_per_day": 3}), {"capacity": 3})
