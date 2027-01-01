"""Delta by original row and geometry pool, keyed to the immutable lane 15 audit."""

from snowrecon_b71_r16_roads import *
from snowrecon_b71_r14_queue import info


def scope16(z):
    ref = "4a661b74cd1f3b0e861156b22505313e6ca47e93"
    raw = subprocess.check_output(["git", "show", ref + ":docs/snowrecon_r164_ledger.json"])
    b = set(prior15()["scope"]["hashes"]) | set(json.loads(raw)["lots"])
    ref165 = "ddd9e27325057b59be1d93145c48998cb589832b"
    raw165 = subprocess.check_output(["git", "show", ref165 + ":docs/snowrecon_r165_ledger.json"])
    assert set(json.loads(raw165)["lots"]) == set(json.loads(raw)["lots"])
    a = set(z["land"])
    for k in prior15()["towns"]:
        assert not k.startswith("01")
        a.update(ledger15(k)["members"].values())
    assert not a & b
    return dict(
        commit165=ref165,
        ledger165=sha(raw165),
        lots165=sorted(json.loads(raw165)["lots"]),
        method=ref,
        frozen164=sha(raw),
        extra=sorted(b - set(prior15()["scope"]["hashes"])),
        excluded=len(b),
        honshu=len(a),
        intersection=0,
    )


def common():
    setup16()
    a = prior15()
    z = read(L / "proof")
    rings = read(L / "rings")
    plan = read(L / "plan")
    used = read(L / "used16")
    assert read(L / "used17") == [x["key"] for x in plan["log"]]
    assert read(T / "checks14") == a["controls"]
    z["controls"] = read(L / "controls")
    z["baseline"] = {h: a["survey"][h] for h in z["controls"]}
    z["counts"] = Counter(x[1] for x in z["results"])
    z["examples"] = {}
    pools = facilities()
    for gate in z["counts"]:
        j = min(
            (j for j, row in enumerate(z["results"]) if row[1] == gate), key=lambda j: z["results"][j][2]
        )
        h = z["results"][j][0]
        r = z["info"][h]
        z["examples"][gate] = dict(
            r,
            group=z["groups"][j][0],
            travel=travel(r.get("fit", {}).get("line", [r["point"]])[0], pools),
        )
    public = read(L / "public/log.json")
    assert all(hashfile(L / "public" / r["name"]) == r["sha256"] for r in public)
    tested = set(used + z["tested"]) | {
        u for r in rings["rows"].values() for t in r["roads"] for u in t["tested"]
    }
    for h, r in rings["rows"].items():
        assert a["roads"][h]["shortfall"] == 0
        if r["distance"]:
            rr = next(t for t in r["roads"] if t.get("m") == r["distance"] and t["exact"])
            r["travel"] = travel(rr["base"], pools)
    pins = {u: hashfile(locate16(u)) for u in sorted(tested)}
    native = set(plan["cache"]) | {u for r in z["info"].values() for u in r.get("keys", [])}
    receipts = {u: info(locate16(u)) for u in sorted(native) if locate16(u).exists()}
    data = dict(
        parent=hashfile(Path(P15 + ".json")),
        controls=a["controls"],
        snow=a["snow"],
        land=a["land"],
        scope=scope16(z),
        zone=z,
        rings=rings,
        roadLog=used,
        roadPins=pins,
        plan=plan,
        receipts=receipts,
        public=public,
        five=a["five"],
        survey={h: r for h, r in a["survey"].items() if r["verdict"] == "survey pass"},
    )
    write(L / "common", data)


def town(k, x, ready, front):
    screen = read(L / ("screen" + k))
    a = prior15()["towns"][k]
    pool = {}
    outcomes = {}
    total = Counter()
    for i, c in enumerate(a["final"]):
        if a["labels"][c][0] != "unresolved (native coverage)":
            continue
        results = []
        for _, j in a["pieces"][str(i)]:
            h, win = a["pool"][j][:2]
            if j not in pool:
                bounds = screen["data"][h]
                keys = [a["keys"][u] for u in a["windows"][win]]
                result = None
                if bounds[1] < 300:
                    label = "span"
                elif bounds[-1] is None:
                    label = "coarse gap"
                elif bounds[-1] < 140:
                    label = "relief"
                elif not ready.issuperset(keys):
                    label = "pending keys"
                else:
                    d = read(L / ("test" + h))
                    result = compact(d)
                    label = d["verdict"]
                    if label == "road pending":
                        rr = [dict(n.road.nearest(pt), index=idx) for idx, pt in points(d)]
                        assert all(not t["exact"] for t in rr), h
                        label = "unresolved (road)"
                        result.update(roads=rr, replay=read(L / ("detail" + h))["replay"])
                    if label == "fail":
                        front.append((d["relative"], h, dict(x[h], k=k)))
                pool[j] = [bounds, label, result]
            results.append(pool[j][1])
        label = next(
            t
            for t in [
                "unresolved (road)",
                "pending keys",
                "coarse gap",
                n.native.VOID,
                "unresolved (search cap)",
                "unresolved (gain profile)",
                "relief",
                "span",
                "fail",
            ]
            if t in results
        )
        outcomes.setdefault(label, []).append(i)
        total[label] += 1
    print(k, total, flush=True)
    return dict(pool=pool, pins=screen["pins"], outcomes=outcomes, counts=total)


def publish():
    setup16()
    data = read(L / "common")
    data["scope"] = scope16(data["zone"])
    ready = set(data["receipts"])
    data["pending"] = {p.name[6:]: read(p) for p in sorted(L.glob("detail" + "?" * 64))}
    for q in data["pending"].values():
        for rr in [q["roads"]] + [t["roads"] for t in q["smaller"] if "roads" in t]:
            for r in rr:
                for u in r["tested"]:
                    if u not in data["roadPins"]:
                        data["roadPins"][u] = hashfile(locate16(u))
        for t in q["smaller"]:
            for u in t.get("keys", []):
                if u not in ready and locate16(u).exists():
                    data["receipts"][u] = info(locate16(u))
    close = []
    towns = {}
    counts = Counter()
    for k in prior15()["towns"]:
        lookup = {q["shape"]: q for q in reversed(read(W / ("cases" + k))["queue"])}
        towns[k] = town(k, lookup, ready, close)
        counts.update(towns[k]["counts"])
    assert sum(counts.values()) == 246595
    front = []
    pools = facilities()
    for i, (_, h, q) in enumerate(sorted(close)[:20]):
        d = read(L / ("test" + h))
        a = dict(q, **compact(d))
        if i < 10:
            a["replay"] = replay15(q, d)
        points(d)
        b = d["votes"][d["selected"]]["base"] if "selected" in d else d["reference"]
        b = d.get("review", {}).get("snow") or b
        a.update(
            snow=b,
            travel=travel(b["point"], pools),
            basis="measured base" if "selected" in d or "review" in d else d["basis"],
        )
        front.append(a)
    schema = dict(
        towns="Join original zero-based rows to lane 15 pieces. Pool index unchanged. Each entry is [bounds, outcome, native detail]. Missing coarse, span and relief scheduling stops remain unresolved. One unresolved component takes priority over component failures.",
        bounds="Mesh codes for eligible pieces, inset span in m, z14 pixel rectangle left/top/right/bottom exclusive at right and bottom, scale (1 DEM10B, 2 DEM5A, 0 incomplete), min/max/relief m. Multiply rectangle by scale. Scheduling only.",
        plan="Town/row to belt. Ranked remainder [key, immediate sets, demand]. Log includes cross-belt completions of eligible windows, including empty responses. No native fills.",
        zone="Groups [lot ordinals, parent row indices], components and results [selected geometry, controlling gate, absolute margin] in parallel. raw:3533 denotes source geometry position, not a parcel number. Distances to the confirmed road network. Where exact is false, nearest public distance is bounded by unseen and distance. All tiles within the corridor tested. Clearance margins in m, pitch and cross in degrees.",
        frontier="Distinct measured failures by shortfall relative to limit, downhill pitch scaled to 30 degrees. No ranking policy change.",
    )
    write(P16 + ".json", dict(data, schema=schema, counts=counts, towns=towns, frontier=front))
    print(counts)


if __name__ == "__main__":
    if "common" in sys.argv:
        common()
    else:
        publish()
