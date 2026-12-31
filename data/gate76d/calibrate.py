"""Re-evaluate the cached native SG grid, route contacts and YC exclusion twice."""

import snowrecon_cal74 as cal
from baseline import *
from unittest.mock import patch
from functools import partial


def run():
    cal.DOC = Path(".west/d76")
    cal.init()
    old = read(OLD / "calibration.json")
    for flag in (False, True):
        with patch.object(
            gate, "decision", partial(gate.decision, discretion_with_steep_review=flag)
        ):
            cal.report()
        report = read(cal.DOC / "calibration.json")
        for k in ["ranking", "lidar", "corridor", "options"]:
            assert report[k] == old[k]
        print("Reproduced", flag)


if __name__ == "__main__":
    run()
