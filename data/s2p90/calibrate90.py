"""Replay both S2 modes on the existing 10 m and native Sweet Grass caches."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import snowrecon_cal74 as cal
import snowrecon_search_gate2_private as s2p
from baseline import hashes, read, D, OLD


def run():
    fits = hashes()
    assert len(fits) == 70 and fits == read(D / "before.json")
    cal.init()
    old = read(OLD / "calibration.json")
    original = cal.gate.paths
    g = cal.sh.geometry.shape(read(cal.sg.OUT)["card"]["geometry"])
    project, inv, _ = cal.n.w.projector(g.centroid.x)
    p = cal.transform(project, g)
    digest = s2p.source_hash(p)

    def constrained(z, t, **kw):
        if "footprint" in kw:
            return original(z, t, **kw)
        return s2p.paths(z, t, private=p, source_sha256=digest, **kw)

    result = {}
    with TemporaryDirectory() as d:
        for mode in ["S2", "S2-P"]:
            root = Path(d)
            (root / "coarse").mkdir(exist_ok=True)
            for name in (
                "ratios",
                "base-north-west.clipped",
                "hint",
                "source.json",
                "bytes",
                "disk",
                "coarse/bytes",
                "coarse/disk",
            ):
                target = root / name
                if not target.exists():
                    target.symlink_to((cal.W / name).resolve())
            with patch.object(cal, "W", root), patch.object(
                cal, "DOC", root
            ), patch.object(
                cal.gate, "paths", constrained if mode == "S2-P" else original
            ):
                cal.surface()
                cal.report()
            report = read(root / "calibration.json")
            for k in ("lidar", "options"):
                assert report[k] == old[k]
            for a, b in zip(report["ranking"], old["ranking"]):
                assert a["lots"] == b["lots"] and a["land"] == b["land"]
            c = report["corridor"]
            assert c["fit"]["floor_m"] == 2236.420707153126 and c["upper"]["keep"]
            if mode == "S2-P":
                assert p.buffer(1e-6).covers(
                    cal.transform(project, cal.sh.geometry.shape(c["line"]))
                )
            result[mode] = {
                k: c[k] for k in ("drop_m", "bottom_m", "top_m", "rank_m", "overlaps")
            }
    print(json.dumps(dict(source_sha256=digest, hashes=len(fits), modes=result)))


if __name__ == "__main__":
    run()
