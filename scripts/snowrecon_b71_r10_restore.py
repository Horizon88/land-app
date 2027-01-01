"""Restore only previously pinned public MLIT A45 forest polygons before the offline census."""

from snowrecon_b71_r10_archive import *
from snowrecon_b71_r7_land import get
import snowrecon_b71_r7_land as forest


def pins():
    prior = {
        k: v if isinstance(v, str) else v["sha256"]
        for k, v in read("docs/snowrecon_b71_r6.json")["landSources"].items()
        if isinstance(v, str) or isinstance(v, dict) and "sha256" in v
    }
    prior.update(read("docs/snowrecon_b71_r9_windows.json")["layers"])
    return prior


if __name__ == "__main__":
    forest.guard = disk
    for pre in ("15", "16", "21", "20", "02", "03", "05", "06"):
        file = f"A45-24_{pre}_SHP.zip"
        expected = pins()[file]
        p = T / file
        if not p.exists():
            subprocess.run(["df", "-h", "."], check=True)
            disk()
            assert get("https://nlftp.mlit.go.jp/ksj/gml/data/A45/A45-24/" + file, p)
        assert digest(p) == expected
        print(file, p.stat().st_size, flush=True)
