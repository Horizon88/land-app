"""Alternative bases must have two real, connected cat legs."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from snowrecon_live_crb import alternative


def test_station():
    station = json.loads(Path("docs/snowrecon_crb_belt.json").read_bytes())["table"][
        "R93-1a6410910877"
    ]
    assert round(alternative(station)["road"], 2) == 310.75
    approach, climb = station["cat"]
    for legs in (
        [],
        [climb],
        [approach, dict(climb, max_grade=25.01)],
        [dict(approach, path=approach["path"][::-1]), climb],
    ):
        assert alternative(dict(station, cat=legs)) is None
    for change in (
        {"votes": 11},
        {"road_m": 1001},
        {"gate": "base land not verified clear"},
    ):
        assert alternative(dict(station, best=dict(station["best"], **change))) is None
