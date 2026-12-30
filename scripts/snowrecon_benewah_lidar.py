"""Repeat the exact Benewah comparison grid with #302 measurements."""

import json
import subprocess
from unittest.mock import patch
import shapely as sh
from shapely.ops import transform
import snowrecon_fs_edge_corners as e

BASE = "b8b47d5a4b7ee67f08f82647d0e47ba3718232de"
UID = "FSE-291-ID-49468D04D3066FF9"
WORK = e.ROOT / ".west/ben"
OUT = e.ROOT / "data/snowrecon_us_benewah_lidar.json"


def snapshot(name, ref=BASE):
    return json.loads(subprocess.check_output(["git", "show", ref + ":" + name]))


def run():
    e.guard()
    WORK.mkdir(exist_ok=True, parents=True)
    claims = snapshot("data/snowrecon_us_lidar_claims.json")
    deck = "docs/snowrecon_us/fs-edge/id-counties"
    r = next(v for v in snapshot(deck + ".json")["rows"] if v["snowrecon_id"] == UID)
    key = r["parcel"]
    assert [v["id"] for k, v in claims.items() if key in k.split("+")] == [UID]
    ref = next(
        v
        for v in snapshot(deck + "/report.json")["sources"].values()
        if UID in v["layouts"]
    )
    meter = e.Meter()
    epsg, p, inv = e.west.rt.project(r)
    assert epsg == ref["epsg"]
    bounds = sh.box(*ref["bounds"]).buffer(-25.5)
    query = dict(r, geometry=sh.geometry.mapping(transform(inv, bounds)))
    source = dict(products=ref["products"], host="prd-tnm.s3.amazonaws.com")
    data = dict(
        date="2026-12-30",
        id=UID,
        lots=[key],
        floor_m=r["floor_m"],
        source=source,
        grid_m=3,
    )
    if not source["products"] and ref.get("reason") == "empty TNM index":
        data.update(
            status="no_lidar", meter=dict(vars(meter), limit=2**31, end=e.guard())
        )
        e.save(OUT, data)
        return
    try:
        with patch.object(e.west.prior, "LIMIT", 2**31), e.west.prior.gateway(
            meter
        ) as register:
            grid = e.west.prior.surface(
                query,
                source["products"],
                register,
                source,
                buffer_m=24,
                private_only=True,
            )
        if isinstance(grid, str):
            raise OSError(grid)
        z, t = grid
        assert source["bounds"] == ref["bounds"]
        source["reference_window_sha256"] = ref["sha256"]
        win = (
            e.rio.windows.from_bounds(*p.buffer(10).bounds, t)
            .round_offsets()
            .round_lengths()
        )
        z, t = z[win.toslices()], e.rio.windows.transform(win, t)
        m, _ = e.west.measure(r, z, t, False, WORK)
        result = e.verdict(r, m, z, t)
        data.update(
            status="measured",
            metrics=m,
            proposed_tier=result["tier"],
            lidar_class=result["check"]["status"],
            check=result["check"],
            binding_gate=result["binding_gate"],
            margin=result["margin"],
        )
    except (OSError, e.requests.RequestException) as exc:
        data.update(status="pending_retry", reason=type(exc).__name__)
    data.update(meter=dict(vars(meter), limit=2**31, end=e.guard()))
    e.save(OUT, data)
    print(data["status"], data.get("margin"), meter.used)


if __name__ == "__main__":
    run()
