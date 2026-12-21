"""Offline checks for wall-clock expiry during network I/O and publication."""
from pathlib import Path
import signal
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import listings_update
from scrape_budget import BudgetExpired, interrupt_at, run_budget


class BudgetTest(unittest.TestCase):
    def test_blocking_call_interrupted_and_outer_timer_restored(self):
        handler = signal.getsignal(signal.SIGALRM)
        with run_budget(1) as (started, deadline):
            self.assertAlmostEqual(deadline - started, 40)
            before = signal.getitimer(signal.ITIMER_REAL)[0]
            with self.assertRaises(BudgetExpired):
                with interrupt_at(time.monotonic() + 0.05):
                    time.sleep(2)
            after = signal.getitimer(signal.ITIMER_REAL)[0]
            self.assertLess(after, before)
            self.assertGreater(after, 0)
        self.assertEqual(signal.getitimer(signal.ITIMER_REAL)[0], 0)
        self.assertEqual(signal.getsignal(signal.SIGALRM), handler)

    def test_expired_deadline_sends_nothing(self):
        with self.assertRaises(BudgetExpired):
            with interrupt_at(time.monotonic() - 1):
                self.fail("entered an expired request")

    def test_stalled_enrichment_leaves_original_intact(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "listings.json"
            path.write_text('[{"u":"held"}]')
            run = listings_update.subprocess.run

            def stall(cmd, check):
                run([sys.executable, "-c", "import time; time.sleep(5)"], check=check)

            with patch.object(listings_update.subprocess, "run", side_effect=stall), \
                    self.assertRaisesRegex(SystemExit, "deadline reached"):
                with run_budget(0.005):
                    with listings_update.edit_listings(path) as rows:
                        rows.append({"u": "pending"})
            self.assertEqual(path.read_text(), '[{"u":"held"}]')
            self.assertEqual(list(Path(tmp).iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
