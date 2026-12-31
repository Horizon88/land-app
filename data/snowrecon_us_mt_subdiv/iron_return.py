"""Format the measured shortfall without promoting a failing layout."""
import json
from pathlib import Path

RULES = json.loads(Path("scripts/snowrecon_us_gates.json").read_text())
OTHER = {"floor", "road", "steep", "transport", "capacity", "vertical"}


def shortfall(return_m, gates):
    miss = RULES["minimum_return_m"] - return_m
    if miss <= 0:
        return ""
    eligible = (
        miss <= RULES["discretion_margin_m"]
        and OTHER <= gates.keys()
        and all(g["pass"] is True for name, g in gates.items() if name != "intermediate")
    )
    return f" · {miss} m short, " + ("discretion only" if eligible else "fail")
