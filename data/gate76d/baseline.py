"""Hash the exact output bytes in field order at the recorded site centroids."""

import json, hashlib, gzip
from pathlib import Path
import snowrecon_search_gate2 as gate
from shapely.geometry import Point

D = Path(__file__).parent
OLD = D.parent / "gate74d"


def read(p):
    return json.loads(
        gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
    )


def save(p, v):
    p.write_text(json.dumps(v, separators=(",", ":"), allow_nan=False) + "\n")


def hashes():
    sites = {"Sweet Grass": read(OLD / "calibration.json")["corridor"]}
    for group in [
        read(OLD / "reported.json")["rows"],
        read(OLD / "lots.json"),
        read(OLD / "nevada.json"),
        read(OLD / "ranks.json"),
    ]:
        sites.update(group)
    out = {}
    for key, v in sites.items():
        f = v["fit"]
        current = gate.site_fit(Point(f["lon"], f["lat"]))
        assert f == current
        out[key] = hashlib.sha256(
            json.dumps(current, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()
    assert len(out) >= 50
    return out


if __name__ == "__main__":
    h = hashes()
    print(len(h))
    save(D / "before.json", h)
