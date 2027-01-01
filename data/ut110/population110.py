"""Each measurement has a source. Aggregate by sorted lot set before scheduling."""

import json, gzip
from pathlib import Path
from collections import Counter

D = Path("data/ut110")
CACHE = "UT|Cache|16-012-0001+16-012-0004"
SUMMIT = "UT|Summit|CD-728+CD-729"
TRIPLE = "UT|Summit|CD-729+CD-738+CD-739"


def read(f):
    p = Path("data") / f
    return json.loads(gzip.open(p).read() if p.suffix == ".gz" else p.read_bytes())


def bands(r, v, h, road, failed):
    b = []
    if 120 <= r <= 150:
        b.append("return")
    if (
        r >= 150
        and road is not None
        and 1000 < road <= 2500
        and set(failed) == {"road"}
    ):
        b.append("road")
    for name, x in [("vertical", v), ("relief", h)]:
        if x is not None and 130 <= x <= 170:
            b.append(name)
    return b


def inventory():
    rows = {}
    ex = read("ut108/review.json")["excluded"]
    blocked = {i.split("|")[-1]: g for g, l in ex.items() for i in l}

    def add(k, src, basis, r, v, h, gap, failed, fit):
        if not k.startswith("UT|"):
            return
        c, parts = k.split("|")[1:]
        k = "UT|" + c + "|" + "+".join(sorted(parts.split("+")))
        row = rows.setdefault(k, dict(observations=[], bands=[]))
        b = bands(r, v, h, gap, failed)
        row["observations"].append(
            dict(
                source=src,
                return_m=r,
                short_m=150 - r,
                vertical_m=v,
                relief_m=h,
                road_m=gap,
                failed=failed,
                bands=b,
            )
        )
        row.update(basis=basis, bands=sorted(set(row["bands"] + b)))
        if fit:
            row.update({key: fit.get(key) for key in ("floor_m", "n", "r2")})
        return row

    def native(k, src, x, basis=None):
        l = x.get("lidar") or x
        if not l.get("inputs"):
            return
        i = l["inputs"]
        fail = [a for a, b in l["gates"].items() if not b["pass"]]
        if all(l.get("safe", {}).get(a) for a in ("cat", "return")) and "steep" in fail:
            fail.remove("steep")
        row = add(
            k,
            src,
            basis or x.get("basis") or x.get("identity") or "ownership_unverified",
            i["return_15_25_m"],
            i["vert_above_floor_m"],
            i["drop"],
            i["road_m"],
            fail,
            x.get("fit"),
        )
        if row and x.get("audit"):
            row["audit"] = x["audit"]
        if row and (x.get("travel") or x.get("getting_there_km")):
            row["travel"] = x.get("travel") or x.get("getting_there_km")

    a = read("snowrecon_us_blocks_ut_nv_id/layouts.json")
    for k, v in read("ut85/compare.json.gz")["records"].items():
        orig = a.get(k, {})
        prior = orig.get("fits", {}).get(str(v["old_floor_m"]), {})
        add(
            "UT|" + v["county"] + "|" + k,
            "ut85/compare",
            orig.get("basis", "ownership_unverified"),
            v["return_m"],
            v["own"]["vertical_m"],
            v["relief_m"],
            prior.get("road_m"),
            v["own"]["failed"],
            v["fit"],
        )
    for src, field in [
        ("gate74d/reported", "rows"),
        ("gate74d/lots", None),
        ("gate76d/2-native", None),
        ("nv78/report", "cards"),
        ("ut81/replay", "data"),
    ]:
        x = read(src + ".json")
        for k, v in (x[field] if field else x).items():
            native(k if k.count("|") == 2 else "UT|" + k, src, v)
    for k, v in read("ut81/review.json")["data"]["others"].items():
        add(
            "UT|" + k,
            "ut81/review",
            v["basis"],
            v["return_m"],
            v["vertical_m"],
            None,
            None,
            ["intermediate"],
            v["fit"],
        )
    for d in ["ut85", "ut88", "nv90", "ut92", "ut94", "ut97", "ut100"]:
        for k, v in read(d + "/review.json")["options"].items():
            native(k, d + "/review", v, "2024 ranch" if d == "ut100" else None)
    for v in read("id105/diff.json")["layouts"]:
        l = (v.get("terrain") or {}).get("native")
        if l and v["parts"][0].startswith("UT|"):
            k = v["parts"][0] + "+" + "+".join(i.split("|")[-1] for i in v["parts"][1:])
            native(
                k,
                "id105/diff",
                dict(lidar=l, fit=v["terrain"].get("fit"), travel=v["travel"]),
                v["basis"],
            )
    x = read("ut108/review.json")
    native(
        TRIPLE,
        "ut108/review",
        dict(lidar=x["native"], fit=x["fit"], travel=x["travel"]),
        "2024 ranch",
    )
    assert set(x["lots"]) == set(TRIPLE.split("|")[-1].split("+"))
    rows[TRIPLE]["audit"] = read("ut108/endpoints.json")
    rows[TRIPLE]["bands"] = ["road"]
    rows[TRIPLE]["observations"].append(
        dict(
            source="ut108/endpoints",
            **rows[TRIPLE]["audit"]["closest"],
            failed=["road"],
            bands=["road"]
        )
    )
    for k, v in rows.items():
        ids = k.split("|")[-1]
        reason = next(
            (blocked[i] for i in [ids] + ids.split("+") if i in blocked), None
        )
        if reason:
            status = "not a lead: resort or club land · " + (
                "Powder Mountain operating parcel entity and mailing match"
                if reason == "Cache"
                else reason
            )
        elif k in (SUMMIT, CACHE):
            status = "priority · unresolved"
        elif k == TRIPLE:
            status = "previous road failure · 1887.695959284603 m"
        elif not v["bands"]:
            status = "outside bands"
        elif v.get("n") == 5 or (v.get("r2") is not None and v["r2"] < 0.4):
            status = "station fit below threshold"
        elif v["basis"] == "single":
            status = "historical single · no verified block in source"
        elif v["basis"] not in ["checked", "same_owner", "2024 ranch"]:
            status = v["basis"]
        else:
            status = "enumerate"
        v["status"] = status
    return dict(
        sorted(
            rows.items(),
            key=lambda kv: (kv[1]["status"].startswith("not a lead"), kv[0]),
        )
    )


if __name__ == "__main__":
    rows = inventory()
    print(len(rows), Counter(x["status"] for x in rows.values()))
    print([k for k, v in rows.items() if v["status"] == "enumerate"])
    (D / "population.json").write_text(json.dumps(rows, separators=(",", ":")))
