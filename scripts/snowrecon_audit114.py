"""Replay the pinned NOAA fit without station substitutions or a new parcel search."""

from snowrecon_o19_114 import old, D, b, read, save, patch, sh, transform, edge
import snowrecon_us_gates as us
import hashlib


def audit():
    q = old.D / "alternative"
    geom = read(q / "basin/retained.json")

    def fit(keys):
        return b.prev.fit(sh.union_all([sh.geometry.shape(geom[k]) for k in keys]))

    route = fit(["Q03"])
    stop = read(q / "stop-8.json")
    full = fit(stop["lots"])
    assert full == stop["fit"] and route == read(q / "stop-0.json")["fit"]
    start = stop["longest"]["start_m"]
    out = []
    center = (full["lat"], full["lon"])
    with patch.object(
        us.sl, "fetch", lambda name, url: (us.sl.CACHE / name).read_text()
    ):
        nearby = [
            k
            for k, (_, _, p) in sorted(us.inventory().items())
            if us.sl.distance(center, p) <= 60
        ]
        valid = [k for k in nearby if us.annual(k)]
        assert valid == [x["id"] for x in full["stations"]]
        for k in valid:
            key, _, pos = us.inventory()[k]
            data = (us.sl.CACHE / key).read_bytes()
            daily = us.observations(k)[2]
            subset = [us.annual(j) for j in valid if j != k]
            loo = us.fitted(subset)
            linear = us.sl.fit(subset)
            out.append(
                dict(
                    id=k,
                    ghcn=key,
                    km=us.sl.distance(center, pos),
                    sha256=hashlib.sha256(data).hexdigest(),
                    first=min(daily).isoformat(),
                    last=max(daily).isoformat(),
                    r2=loo["r2"],
                    floor_m=loo["floor_m"],
                    diagnostic_m=(us.D_STAR - linear["intercept"]) / linear["slope"],
                )
            )
    save(
        D / "floor.json",
        dict(
            route=route,
            full=full,
            start_m=start,
            margin_m=start - route["floor_m"],
            sensitivity_m=start - full["floor_m"],
            stations=out,
            excluded=[k for k in nearby if k not in valid],
            status="start_below_floor",
        ),
    )


if __name__ == "__main__":
    audit()
