"""Run the original S2 and S2-P calibration harness in each flag state."""

from functools import partial
from unittest.mock import patch
import contextlib, io, json
import snowrecon_search_gate2_m1b as m
import calibrate90 as runner
from pathlib import Path

D = Path(__file__).parent


# Patch only the calibration caller's module binding, leaving S2 intact.
class Proxy:
    def __init__(self, flag):
        self.decision = partial(m.decision, m1b=flag)

    def __getattr__(self, key):
        return getattr(m.s2, key)


def run():
    results = {}
    for flag in [False, True]:
        log = io.StringIO()
        with patch.object(runner.cal, "gate", Proxy(flag)), contextlib.redirect_stdout(
            log
        ):
            runner.run()
        results[str(flag)] = json.loads(log.getvalue().splitlines()[-1])
    assert results["False"] == results["True"]
    (D / "controls.json").write_text(json.dumps(results) + "\n")


if __name__ == "__main__":
    run()
