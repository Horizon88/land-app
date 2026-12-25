"""Synthetic terrain tests. No live elevation requests."""
import unittest
from unittest.mock import patch

import numpy as np
from shapely.geometry import box

from scripts import snowrecon_terrain as terrain


def ramp(degrees, length):
    return np.tile(np.arange(length + 1) * np.tan(np.radians(degrees)), (5, 1))


class TerrainTests(unittest.TestCase):
    def test_rounding_preserves_interior(self):
        square = box(1.000002, 1, 2, 2)
        centre = np.array([1.000003, 1.5])
        self.assertEqual(terrain.base_point(square, centre), [1.00001, 1.5])

    def test_masked_plane(self):
        y, x = np.indices((5, 5))
        inside = np.zeros((5, 5), bool)
        inside[1:4, 1:4] = True
        square = box(1, 1, 4, 4)
        samples = (100 + x + 2*y, inside, 1, "test", square, lambda xy: xy, None)
        with patch.object(terrain, "elevation_grid", return_value=samples):
            row, _ = terrain.grid(square)
        self.assertEqual((row["base_m"], row["top_m"]), (103, 109))
        self.assertEqual(row["base_pt"], [1.5, 1.5])
        self.assertEqual(row["top_m"] - row["base_m"], row["relief_m"])

    def test_fall_line_threshold(self):
        for length in (60, 100, 150):
            with self.subTest(length=length):
                grid = ramp(40, length)
                row, masks = terrain.diagnose(grid, np.ones_like(grid, bool), 1, "test")
                self.assertEqual(row["steep_max_run_m"], length)
                self.assertEqual(row["pct_35p"], 100)
                self.assertIs(row["steep_sustained"], length >= 100)
                self.assertTrue(np.all(masks["steep"] == (length >= 100)))

    def test_gap_stops_run(self):
        grid = ramp(40, 150)
        inside = np.ones_like(grid, bool)
        inside[:, 75] = False
        row, masks = terrain.diagnose(grid, inside, 1, "test")
        self.assertEqual(row["steep_max_run_m"], 74)
        self.assertFalse(masks["steep"].any())

    def test_return_measures_vertical_span_of_one_component(self):
        grid = ramp(20, 550)
        inside = np.ones_like(grid, bool)
        row, _ = terrain.diagnose(grid, inside, 1, "test")
        self.assertAlmostEqual(row["return_15_25_m"], 200, delta=10)
        inside[:, 200] = False
        row, masks = terrain.diagnose(grid, inside, 1, "test")
        self.assertEqual(row["pct_15_25"], 100)
        self.assertEqual(row["return_15_25_m"], 127)
        self.assertFalse(masks["return"][:, :200].any())

    @patch.object(terrain.dem, "fetch", side_effect=OSError("offline"))
    def test_failed_tile(self, fetch):
        with patch.object(terrain.dem, "_raw", {}):
            for lon in (-112, 141):
                self.assertEqual(terrain.grid(box(lon, 43, lon+.001, 43.001)), (None, {}))
        self.assertTrue(any("dem_png/14/" in call.args[0] for call in fetch.call_args_list))

    @patch.object(terrain.dem, "png_array")
    def test_japan_fallback(self, read):
        tile = np.zeros((256, 256, 3), dtype=np.uint8)
        read.side_effect = lambda url: None if "dem5a_png" in url else tile
        row, masks = terrain.grid(box(141, 43, 141.001, 43.001))
        self.assertEqual(row["dem"], "DEM10B")
        self.assertEqual(row["relief_m"], 0)
        self.assertEqual(masks, {})
