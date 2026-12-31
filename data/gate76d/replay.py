from baseline import *
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from pyproj import Transformer
from collections import Counter


def controls():
    h = hashes()
    assert h == read(D / "before.json")
    save(D / "after.json", h)
    c = read(OLD / "calibration.json")
    for flag in [False, True]:
        for i, land in [(0, "unresolved"), (-1, gate.land_status(inside=True))]:
            verdict = gate.decision(
                c["lidar"]["inputs"],
                c["corridor"]["fit"],
                lots=c["lidar"]["parts"],
                native_verified=True,
                land=land,
                cat_clear=True,
                descent_clear=True,
                discretion_with_steep_review=flag,
            )
            assert verdict == ("steep terrain review" if i == 0 else gate.EXCLUDED)


def kenai():
    g = read(Path(".west/mask70/AK-blocks"))["lots"]
    ll = Transformer.from_crs(3338, 4326, always_xy=True).transform
    rows = {}
    for k, r in read(OLD / "AK-blocks.json.gz").items():
        p = transform(ll, unary_union([shape(g[i]) for i in k.split("+")]))
        f = gate.site_fit(p)
        old = r["ghcn_only"]
        assert [v["id"] for v in f["stations"]] == old["stations"]
        assert all(f[a] == old[a] for a in ["n", "r2", "floor_m"])
        rows[k] = dict(
            fit=f,
            result="pending_lidar" if f["status"] == "qualified" else f["status"],
            verification="AK-0 unverified",
            land=r["land"],
        )
    print(Counter(v["result"] for v in rows.values()))
    (D / "kenai.json.gz").write_bytes(
        gzip.compress(json.dumps(rows, separators=(",", ":")).encode(), mtime=0)
    )


if __name__ == "__main__":
    controls()
    kenai()
