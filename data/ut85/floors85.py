from leaders import *
import subprocess
import snowrecon_search_gate2 as gate

D = Path("data/ut85")
W = edges.W = Path(".west/ut85")
W.mkdir(exist_ok=True, parents=True)
PIN = "8b5eae4feccb5676c208076ea9bf92a5b7fe8e91"


def flagged():
    a = json.loads(
        subprocess.check_output(
            ["git", "show", PIN + ":docs/snowrecon_us/audit82/audit.json"]
        )
    )
    r = {k: v for k, v in a.items() if v.get("replay_status")}
    assert len(r) == 1595
    return {k: v for k, v in r.items() if v["state"] in ["UT", "NV", "AK"]}


def shapes():
    rows = flagged()
    for url in sorted({v["source"] for v in rows.values()}):
        ids = sorted(
            {j for v in rows.values() if v["source"] == url for j in v["lots"]}
        )
        f = W / (url.split("/")[-3] + ".geo")
        if f.exists():
            continue
        out = defaultdict(list)
        for j in range(0, len(ids), 60):
            data = edges.get(
                url + "/query",
                params=dict(
                    where="PARCEL_ID IN (" + ",".join(map(repr, ids[j : j + 60])) + ")",
                    outFields="PARCEL_ID",
                    f="geojson",
                    outSR=4326,
                    geometryPrecision=9,
                ),
            ).json()
            for x in data["features"]:
                out[x["properties"]["PARCEL_ID"]].append(x["geometry"])
        print(f, len(out), len(ids), flush=True)
        assert set(out) == set(ids)
        write(f, out)


def fit_rows():
    rows = flagged()
    geo = {
        i: sh.union_all([sh.make_valid(sh.geometry.shape(g)) for g in vals])
        for f in W.glob("Parcels*.geo")
        for i, vals in read(f).items()
    }
    fits = {}
    for k, v in rows.items():
        g = sh.union_all([geo[i] for i in v["lots"]])
        f = gate.site_fit(g)
        assert all(f[j] == x for j, x in v["fit"].items()), k
        fits[k] = f
    write(W / "fits", fits)
    print(len(fits))


def verdict(m, vertical):
    g = m["gates"]
    inputs = dict(
        drop=g["vertical"]["value"],
        vert_above_floor_m=vertical,
        ski_ac_above_floor=g["floor"]["ski_ac"],
        road_m=m["road_m"],
        steep_sustained=not g["steep"]["pass"],
        return_15_25_m=m["return_m"],
        transport=bool(g["transport"]["value"]),
        models={"private_tracked": dict(days_without_refill=m["days"])},
    )
    a = gate.us.evaluate(inputs)
    failed = [k for k, v in a["gates"].items() if not v["pass"]]
    status = a["tier"]
    if failed == ["steep"] and m["cat_clear"] and m["return_clear"]:
        status = "steep terrain review"
    if gate.steep_discretion(inputs, m["cat_clear"], m["return_clear"]):
        status = "discretion_with_steep_review"
    return dict(status=status, vertical_m=vertical, failed=failed)


def compare():
    rows = flagged()
    fits = read(W / "fits")
    base = Path("data/snowrecon_us_blocks_ut_nv_id")
    layouts = read(base / "layouts.json")
    corners = read(base / "corners.json")
    retries = {
        i["lots"]: i for i in read("data/snowrecon_us_block_meagher/retries.json")
    }
    nodes = read("data/ut71/nodes.json.gz")
    scope = {
        i["snow"]["floor_m"]: i["snow"] for i in read(base / "scope.json")["sites"]
    }
    old = set(v["earlier_floor_m"] for v in rows.values())
    catalogue = {}
    for f in nodes["nodes"]:
        h = f["floor_m"]
        if h not in old:
            continue
        assert scope[h]["n"] == f["n"]
        v = dict(
            n=f["n"],
            r2=f["r2"],
            floor_m=h,
            stations=[dict(id=i, ghcn=nodes["stations"][i]) for i in f["stations"]],
        )
        assert catalogue.setdefault(h, v) == v
    assert old == catalogue.keys()
    out = {}
    for k, v in rows.items():
        h = v["earlier_floor_m"]
        if k in layouts:
            m = layouts[k]["fits"][str(h)]
            high = max(corners[i]["high_m"] for i in v["lots"])
        else:
            assert retries[k]["floor_m"] == h
            m = retries[k]["result"]
            assert m["vertical_m"] < m["gates"]["vertical"]["value"]
            high = h + m["vertical_m"]
        drop = m["gates"]["vertical"]["value"]
        assert min(drop, high - h) == m["vertical_m"]
        fit = fits[k]
        assert all(fit[j] == x for j, x in v["fit"].items())
        before = verdict(m, m["vertical_m"])
        after = verdict(m, min(drop, high - fit["floor_m"]))
        b, a = before["status"], after["status"]
        assert fit["status"] == "qualified"
        positive = {"pass", "steep terrain review"}
        label = "unchanged"
        if b not in positive and a in positive:
            label = "fail_to_pass_candidate"
        elif b in positive and a not in positive:
            label = "pass_to_fail"
        elif b != a and "discretion" in a:
            label = "to_M1_discretion"
        elif a != b:
            raise ValueError((k, b, a))
        out[k] = dict(
            county=v["county"],
            source=v["historic_ref"],
            old_floor_m=h,
            fit=fit,
            old=before,
            own=after,
            change=label,
            return_m=m["return_m"],
            high_m=high,
            relief_m=drop,
        )
    print(
        Counter(i["change"] for i in out.values()),
        Counter((i["old"]["status"], i["own"]["status"]) for i in out.values()),
    )
    u = read("data/ut81/review.json")["data"]
    report = dict(
        pin=PIN,
        compare_only=True,
        counts={
            key: sum(i["change"] == key for i in out.values())
            for key in [
                "unchanged",
                "fail_to_pass_candidate",
                "pass_to_fail",
                "to_floor_near_miss",
                "to_no_R0_floor",
                "to_M1_discretion",
            ]
        },
        historical=catalogue,
        records=out,
        attention=[k for k, v in out.items() if v["change"] == "pass_to_fail"],
        M1=list(u["others"]),
        excluded=dict(
            u["excluded"],
            Cache=list(u["cache"]["lots"]),
            extensions=list(u["cache"]["groups"]),
        ),
    )
    (D / "compare.json.gz").write_bytes(
        gzip.compress(json.dumps(report, separators=(",", ":")).encode(), mtime=0)
    )


if __name__ == "__main__":
    shapes()
    fit_rows()
    compare()
