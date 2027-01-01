from population110 import CACHE, SUMMIT, D, read, inventory
import json, sys, shutil
from pathlib import Path


def evidence(k, v, docs):
    d = v["observations"][-1]["source"]
    doc = docs[d]
    x = doc["rows"][k[3:]] if d == "gate74d/reported" else doc["options"][k]
    l = x.get("lidar") or x
    flags = {}
    for i in k.split("|")[-1].split("+"):
        part = k.rsplit("|", 1)[0] + "|" + i
        if d == "gate74d/reported":
            f = read("ut71/flags.json")["counties"]["Cache"]["lots"][i]
            building, high = f["built"], f["high_assessed"]
        elif d == "ut100/review":
            f = doc["lots"][part]["flags"]
            building, high = f["building"], f["high_assessed_value"]
        else:
            f = doc["flags"]["checks"][part]["flags"]
            building, high = f["built"], f["high"]
            if k == CACHE:
                building, high = "conflicting", True
        flags[i] = dict(building=building, high=high)
    return dict(
        steep_pct=l["steep_pct"],
        longest_section_m=l["longest_m"],
        safe=l["safe"],
        exposure=l["exposure"]["avalanche_exposure"]["area_m2"],
        days=l["inputs"]["models"]["private_tracked"]["days_without_refill"],
        flags=flags,
    )


def table(rows, stops):
    docs = {
        d: read(d + ".json")
        for d in [
            "gate74d/reported",
            "ut88/review",
            "ut92/review",
            "ut94/review",
            "ut100/review",
        ]
    }
    cards = {}
    for k, v in rows.items():
        if k not in (CACHE, SUMMIT) and v["status"] != "enumerate":
            continue
        a = v.get("audit") or {}
        r = stops.get(k)
        prior = max(
            [x["return_m"] for x in v["observations"]]
            + [(a.get("longest") or {}).get("return_m", 0)]
        )
        if r:
            assert r["longest_m"] >= prior, (k, r["longest_m"], prior)
            if a:
                assert (r["endpoints"], r["qualifying"], r["above_within"]) == (
                    a["ends"],
                    a["qualified"],
                    a["reachable"],
                )
            ends, qualified, reach = r["endpoints"], r["qualifying"], r["above_within"]
            inside, closest = r["inside"], r["closest"]
        else:
            assert a and k.startswith("UT|Summit|")
            ends, qualified, reach = a["ends"], a["qualified"], a["reachable"]
            inside, closest = a["road_best"], a["closest"]
        assert bool(reach) == (k in (CACHE, SUMMIT))
        result = (
            "Terrain gates met · held"
            if reach
            else (
                "No qualifying stop within 1 km" if qualified else "Return below 150 m"
            )
        )
        cards[k] = dict(
            method="#689 replay" if r else "#659 saved stop search",
            prior_m=prior,
            ends=ends,
            qualified=qualified,
            reach=reach,
            inside=inside,
            closest=closest,
            result=result,
            **evidence(k, v, docs)
        )
    return cards


def publish():
    rows = inventory()
    cards = table(rows, read("ut110/stops.json"))
    (D / "cards.json").write_text(json.dumps(cards, separators=(",", ":")))
    lines = [
        "# Utah · stops on 1 m lidar",
        "",
        "Distances in metres. Prior is the longest saved drop. Reach requires 150 m, a start at or above the floor and an endpoint within 1 km. A dash means no such endpoint. Both terrain clears remain unresolved under Rule 10.",
        "",
        "|Layout|Source|Prior|Stops|≥150|Reach|In range drop / gap|Nearest qualifying gap|",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for k, v in cards.items():
        i = v["inside"]
        c = v["closest"]
        lines.append(
            "|{}|{}|{}|{}|{}|{}|{}|{}|".format(
                k.replace("|", " "),
                v["method"],
                v["prior_m"],
                v["ends"],
                v["qualified"],
                v["reach"],
                str(i["return_m"]) + " / " + str(i["road_m"]) if i else "—",
                c["road_m"] if c else "—",
            )
        )
    (D / "results.md").write_text("\n".join(lines) + "\n")


def finish():
    from summary76 import meter

    W = Path(".west/nv90")
    write = lambda p, d: p.write_text(json.dumps(d))
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    m = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) == len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and m["acquired_bytes"] < 2**30
    )
    print(m)
    write(D / "disk.json", dict(**logs, **m))
    if (
        not (W / "ut110-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    publish()
    if "finish" in sys.argv:
        finish()
