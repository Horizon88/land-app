"""Run pinned calibration stages in separate processes before opening region inputs."""

from pathlib import Path
import subprocess, sys
import snowrecon_cal74 as cal
import snowrecon_search_gate2 as gate

PIN = "4b4a85e5bd7bef01148417313d1a97dce9e0ba1e"
DOSSIER = "083f34f2a791367d67882cfeca71817677b42c22"
OUT = Path(__file__).resolve().parent
WORK = Path(".west/d74")


def pinned():
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            PIN,
            "--",
            "scripts/snowrecon_search_gate2.py",
            "scripts/snowrecon_cal74.py",
        ],
        check=True,
    )
    c = cal.read(OUT / "calibration.json")
    assert c["ranking"][-1]["land"] == gate.EXCLUDED
    assert set(c["ranking"][0]["lots"]) == set(cal.edge.ob.SWEET_IDS[:3])
    assert c["corridor"]["fit"]["floor_m"] == 2236.420707153126
    assert c["lidar"]["inputs"]["return_15_25_m"] == 482.558837890625
    assert c["lidar"]["inputs"]["vert_above_floor_m"] == 804.4054647218741
    return c


if __name__ == "__main__":
    if "report" not in sys.argv:
        for stage in ["replay", "ground", "terrain", "surface"]:
            subprocess.run(
                [sys.executable, "scripts/snowrecon_cal74.py", stage], check=True
            )
    cal.DOC = OUT
    cal.init()
    cal.report()
    pinned()
