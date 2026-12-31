"""Run 138: test continuous-return station agreement without changing policy."""

import argparse
import os
from functools import lru_cache
from unittest.mock import patch

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr138")
import snowrecon_continuous_return as crb
import snowrecon_crb_belt as belt
from snowrecon_crb_belt import core, lidar, r, T

CONTROLS = (r.AKA, "HB-035", "MP-08")


def crb_station_votes(result):
    """A positive drop requires an in-band edge and CR-B's legal 10 m connector."""
    values = result["estimates"]
    if len(values) != 16:
        raise ValueError("expected all sixteen Japan grids")
    return sum(float(x) > 0 for x in values)


def control(i, g, d, roads):
    card = d["cards"][i]
    src = lidar.surface(g)
    assert src[2] == 1 and src[4] == card["digest"]
    paths = belt.lines(g, src)
    points = belt.connected_minima(g, src, paths)
    points.append(card["base"])  # recorded point is retained for comparison
    old = belt.component_votes(g, src, points)
    measure = belt.station_measurer(g, src)
    parts = belt.parcels(i, d)
    results = []
    for point in points:
        result = measure(point)
        results.append(
            dict(point=point, votes=crb_station_votes(result), result=result)
        )
    ski_m = min(l.get("area_m", l.get("ski_m")) for l in parts)
    trials, best = belt.best_station(g, results, parts, roads, ski_m <= 0)
    for a, v, x in zip(trials, old, results):
        a.update(old_votes=v, estimates=x["result"]["estimates"])
    recorded = trials[-1]
    assert recorded["estimates"] == card["estimates"]
    print(i, recorded["median"], recorded["p25"], "best", str(best)[:300], flush=True)
    assert best
    # Independent replay at the chosen point, including the final connector.
    assert crb.measure(g, best["point"], src)["estimates"] == best["estimates"]
    prior = r.read("crb_belt")["table"][i]
    selected = next(t for t in trials if t["point"] == best["point"])
    return dict(
        surface=src[4],
        trials=trials,
        recorded=recorded,
        best=best,
        old_votes=selected["old_votes"],
        prior_max=prior["max_votes"],
        travel=prior["travel"],
        rule10=prior["rule10"],
        ski_m=ski_m,
        lots=[l["ref"] for l in parts],
        geometry=card["geometry"],
    )


def controls(limit):
    belt.phase("controls")
    d = r.read("crb")
    gs = {i: belt.shape(d["cards"][i]["geometry"]) for i in CONTROLS}
    roads = belt.road_cache(gs)
    out = {}
    for i, g in gs.items():
        assert not belt.reserve(r.keys(g, 17), limit)
        x = control(i, g, d, roads)
        out[i] = x
        r.save(T / ("control-" + i), x)
    return out


def diagnostics(out):
    failures = []
    a, h, m = [out[i]["best"] for i in CONTROLS]
    if abs(a["median"] - 178.36) > 0.5 or abs(a["p25"] - 178.27) > 0.5:
        failures.append(r.AKA)
    if (round(h["median"], 2), round(h["p25"], 2)) != (120.21, 119.68):
        failures.append("HB-035")
    if m["median"] >= 150:
        failures.append("MP-08")
    return failures


def main():
    p = argparse.ArgumentParser()
    for key in ("controls", "review", "extensions"):
        p.add_argument("--" + key, action="store_true", required=key == "controls")
    p.add_argument(
        "--max-new-tiles",
        type=int,
        default=3000,
        choices=range(3001),
        metavar="0..3000",
    )
    args = p.parse_args()
    with r.guard(), patch.object(lidar, "load", belt.load), patch.object(
        core, "transformer", lru_cache(96)(core.transformer)
    ):
        out = controls(args.max_new_tiles)
        failures = diagnostics(out)
        report = dict(
            controls=out,
            failed=failures,
            scope="Control diagnostics only. No search, ranking or lookup rows.",
            decision="One vote for each of 16 grids with positive in-band drop connected to the station via the CR-B runout and final connector. Require at least 12 votes. Retain the recorded point alongside the six D1 endpoints and connected minima.",
            manifest={
                f.name: r.view.digest(f) if f.stat().st_size else "404"
                for f in sorted(T.glob("dem1a_png-*.png"))
            },
        )
        r.save(
            r.D / "snowrecon_crb_station.json",
            r.inputs.stamped(r.inputs.CRB_STATION, report),
        )
        belt.phase("controls complete")
        if failures:
            print("Control mismatch:", failures)
        if args.review or args.extensions:
            raise SystemExit(
                "Stopped before sweep. Station definition requires supervisor review."
            )


if __name__ == "__main__":
    main()
