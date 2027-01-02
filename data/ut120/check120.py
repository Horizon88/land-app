"""Count contributing cells from the original sparse windows before cleanup."""

from run120 import m, patch
from types import SimpleNamespace
import verify118, sys


def audit(stage):
    def load(key):
        return (
            [v for v in m.load(stage) if v.get("shortlist", True)]
            if key == "desk"
            else m.load(stage + "-" + key)
        )

    def save(key, data):
        m.save(stage + "-" + key, data)

    with patch.object(verify118, "m", SimpleNamespace(W=m.W, save=save, load=load)):
        verify118.audit()
    for k, v in load("results").items():
        print(
            k,
            v["status"],
            v.get("short_m"),
            v.get("margin_m"),
            v.get("valid_required_cells"),
            flush=True,
        )


if __name__ == "__main__":
    audit(sys.argv[1])
