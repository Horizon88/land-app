"""Pin-specific shoreline evidence and the general coastline fallback."""
import unittest

from scripts.global_distances import coast_distance


class CoastDistance(unittest.TestCase):
    def test_jadrija_detailed_coastline_applies_only_at_corrected_pin(self):
        pin = dict(lat=43.7404, lon=15.8731)
        self.assertEqual(coast_distance(pin, 2.5485), 0.03)
        self.assertEqual(coast_distance(dict(pin, lon=15.90), 2.5485), 2.55)
        self.assertIsNone(coast_distance(dict(pin, lat=45), 51))
