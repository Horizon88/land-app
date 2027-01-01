"""Reconcile per-layout evidence and release only public measurements and aggregates."""

from snowrecon_field102 import F, field, f, init
from snowrecon_edge102 import P, a, c, read, save, setup, sh
from snowrecon_park102 import D, d
from collections import Counter
import hashlib, sys
from itertools import combinations


def publish():
    rows = read(F / "layouts")
    rows.update(read(F / "measured"))
    travel = read(F / "travel")
    assert rows.keys() == travel.keys()
    land = read(D / "land.json")
    boundary = read(D / "boundary.json")
    prior = read(D / "citations.json")
    for i, x in boundary.items():
        x["previous"] = sorted(set(x["previous"]) | set(prior["lots"].get(i, [])))
    save(D / "boundary.json", boundary)
    for k, x in rows.items():
        assert x["reason"] != "queued" and k not in prior["excluded"]
        x["travel_km"] = travel[k]
        x["flags"] = {
            i: [
                tag
                for tag in ("built", "high_value", "subdivision_trigger")
                if land[i][tag]
            ]
            for i in x["lots"]
        }
        x["clipped_contacts"] = {
            i
            + "+"
            + j: c.contact(
                sh.from_wkb(a.land("MT", i)["private"]),
                sh.from_wkb(a.land("MT", j)["private"]),
            )
            for i, j in combinations(x["lots"], 2)
        }
        if "measurement" in x:
            x["under_150_m"] = 150 - x["measurement"]["return_m"]
            x["shape_note"] = (
                "Road reaches the pair. Compared with the Sweet Grass trio’s 482.558837890625 m return, the 15–25° descent breaks early despite substantial height. Both mapped routes avoid sustained steep terrain."
            )
    save(
        D / "layouts.json",
        dict(sorted(rows.items(), key=lambda kv: kv[1]["land"] == f.gate.EXCLUDED)),
    )
    peaks = read(D / "peaks.json")
    top = read(F / "top")
    for x in top:
        x["peak"] = peaks[x["corner"]]
        x["land"] = land[x["corner"]]["land"]
    save(D / "top.json", sorted(top, key=lambda x: x["land"] == f.gate.EXCLUDED))
    save(
        D / "near.json",
        dict(
            floor=[
                k for k, x in rows.items() if x["fit"]["status"] == "floor_near_miss"
            ],
            native={
                k: x["under_150_m"]
                for k, x in rows.items()
                if abs(x.get("under_150_m", 99)) <= 5
            },
        ),
    )
    summary = dict(
        layouts=len(rows),
        reasons=Counter(x["reason"] for x in rows.values()),
        screened=sum("screen" in x for x in rows.values()),
        native=sum("measurement" in x for x in rows.values()),
        controls=field.controls()[:2],
        flags=Counter(
            t
            for x in land.values()
            for t in ("built", "high_value", "subdivision_trigger")
            if x[t]
        ),
        adjacencies=sum(
            len(v) for g in read(D / "neighbours.json").values() for v in g.values()
        ),
    )
    print(summary)
    save(D / "summary.json", summary)


def logs():
    runs = {}
    for file in sorted(D.glob("*-requests.json")):
        stage = file.name.split("-")[0]
        log = read(file)
        for row in log["requests"]:
            if "/Elevation/13/" in row["url"]:
                row["source"] = "USGS 1/3 arc-second"
            if "?" in row["url"] and "outfields=" in row["url"].lower():
                url, params = row["url"].split("?", 1)
                row.update(
                    url=url, params_sha256=hashlib.sha256(params.encode()).hexdigest()
                )
        save(file, log)
    for tile in read(P / "plan"):
        request = D / (tile + "-requests.json")
        disk = D / (tile + "-disk.json")
        runs[tile] = dict(
            **read(P / (tile + ".meter")),
            disk=read(disk),
            log=read(request) if request.exists() else None
        )
    save(D / "terrain.json", runs)
    for file in D.glob("n??w???-*.json"):
        file.unlink()


def clean():
    for stage in ("sma", "strip", "field"):
        setup(stage)
        d.clean(stage)


if __name__ == "__main__":
    init()
    for op in sys.argv[1:]:
        globals()[op]()
