"""Replay the changed public-land cases against the same road and terrain gates."""

from snowrecon_r160_fit import *
from snowrecon_r160_proof import box
from snowrecon_r160_screen import straight


def restore():
    d = read(inp.R160)
    for k in d["newRoad"] + d["newDEM"]:
        files[k] = D / (k.replace("/", "-") + (".png" if k.startswith("17/") else ""))
    return d


def roads():
    d = restore()
    groups, g, a = load("groups")
    data = {}
    used = set(d["first"]["pins"])
    missing = set()
    for i, z in g.items():
        x = data[i] = dict(count=len(groups[i]), area=z.area)
        b = z.buffer(-10)
        span = max(
            [
                math.hypot(v.bounds[2] - v.bounds[0], v.bounds[3] - v.bounds[1])
                for v in sh.get_parts(b)
                if not v.is_empty
            ]
            + [0]
        )
        x["span"] = span
        if span < 300:
            x.update(status="inset span", limit=300, margin=300 - span)
            continue
        ks = roadkeys(z)
        used.update(k for k in ks if k in files)
        missing.update(k for k in ks if k not in files)
    print("used", len(used), "missing", len(missing), flush=True)
    tree, refs = network(used, files)
    gaps = sorted(missing)
    holes = sh.STRtree([box(k) for k in gaps])
    required = collections.Counter()
    for i, x in data.items():
        if "status" in x:
            continue
        b = g[i].buffer(-10)
        j = tree.nearest(b)
        seg = tree.geometries[j]
        dist = b.distance(seg)
        x.update(observed=dist, tile=refs[j][0])
        hits = holes.query(b, predicate="dwithin", distance=min(1000, dist))
        if len(hits):
            keys0 = sorted(gaps[h] for h in hits)
            required.update(keys0)
            x.update(status="corridor unproven", missing=keys0)
        elif dist > 1000:
            x.update(
                status="outside corridor",
                limit=1000,
                margin=min(
                    [dist]
                    + [
                        b.distance(holes.geometries[h])
                        for h in holes.query(b, predicate="dwithin", distance=dist)
                    ]
                )
                - 1000,
            )
        else:
            x.update(status="candidate")
    print(
        collections.Counter(x["status"] for x in data.values()),
        required.most_common(16),
        flush=True,
    )
    print(
        "ext",
        [(i[:16], x["observed"]) for i, x in data.items() if i.startswith("extension")],
    )
    print(
        "inside",
        [
            (i[:7], x["count"], int(x["area"]))
            for i, x in data.items()
            if x["status"] == "candidate"
        ][:30],
    )
    write(T / "deltaRoad", data)
    save("deltaNetwork", (tree, refs, used))
    write(T / "request", [k for k, n in required.most_common(16)])


if __name__ == "__main__":
    roads()


def refine():
    d = restore()
    pending = [
        set(x["missing"]) for x in read(T / "deltaRoad").values() if "missing" in x
    ]
    queue = set()
    while len(queue) < 150 - len(d["newRoad"]):
        options = [
            v - queue
            for v in pending
            if v - queue and len(v | queue) <= 150 - len(d["newRoad"])
        ]
        if not options:
            break
        choice = max(
            options,
            key=lambda s: (sum(v <= s for v in options) / len(s), -len(s), sorted(s)),
        )
        queue.update(choice)
    assert len(queue) + len(d["newRoad"]) <= 150
    write(T / "suppRoad", sorted(queue))
    acquire(sorted(queue))
    roads()


def native_scan():
    d = restore()
    groups, g, a = load("groups")
    tree, refs, used = load("deltaNetwork")
    data = read(T / "deltaRoad")
    queue = []
    for i in sorted(
        data, key=lambda k: (data[k]["status"] != "candidate", len(keys(geo(g[k]))), k)
    ):
        x = data[i]
        if x["status"] not in ("candidate", "corridor unproven"):
            continue
        ks = keys(geo(g[i]))
        missing = [k for k in ks if k not in files and k not in queue]
        if len(queue) + len(missing) + len(d["newDEM"]) <= 1500:
            queue += missing
    print("new DEM", len(queue), flush=True)
    write(T / "suppDEM", queue)
    acquire(queue)
    survey = {}
    for i, x in data.items():
        if x["status"] not in ("candidate", "corridor unproven"):
            continue
        z = g[i]
        ks = keys(geo(z))
        used.update(set(ks) & set(files))
        survey[i] = bounds(z)
    write(T / "suppBounds", survey)
    print(
        collections.Counter(
            "bound" if "lo" in v else "void" if "missing" not in v else "missing"
            for v in survey.values()
        )
    )


def finish():
    d = restore()
    groups, g, a = load("groups")
    tree, refs, used = load("deltaNetwork")
    data = read(T / "deltaRoad")
    survey = read(T / "suppBounds")
    newdem = read(T / "suppDEM")
    newroad = read(T / "suppRoad")
    for k in newdem + newroad:
        files[k] = D / (k.replace("/", "-") + (".png" if k.startswith("17/") else ""))
    used.update(newdem + newroad)
    estimates = m.depths(
        {
            m.opp.snow.mesh_code(*x["point"][::-1])
            for x in survey.values()
            if "point" in x
        }
    )
    for i, v in survey.items():
        x = data[i]
        z = g[i]
        used.update(set(keys(geo(z))) & set(files))
        x["terrain"] = v
        if "lo" not in v:
            x["roadStatus"] = x["status"]
            x.update(status="native coverage unresolved")
            continue
        p = v["point"]
        x["snow"] = m.snow(
            p, v["z"], "Kamikawa" if p[0] > 141.6 else "Shiribeshi", estimates
        )
        x["bound"] = v["hi"] - v["lo"]
        x["roadStatus"] = x["status"]
        if x["bound"] < 145:
            x.update(status="native relief ceiling", limit=145, margin=145 - x["bound"])
            continue
        if z.area < 30000:
            x.update(straight(z))
            if "length" not in x:
                x.update(status="below 3 ha · span unproven")
                continue
        if x["snow"]["live"] != "pass":
            x.update(
                status="snow hold",
                limit=159.41,
                margin=159.41 - x["snow"]["mesh"]["G02-12"],
            )
            continue
        if x["status"] == "candidate":
            x["trial"] = test(z, x, tree, refs)
            x["status"] = x["trial"]["status"]
    print(collections.Counter(v["status"] for v in data.values()), flush=True)
    for k, x in data.items():
        if x.get("roadStatus") == "candidate":
            print(k[:13], x["status"], x.get("bound"), flush=True)
        x["members"] = groups[k]
    towns = {}
    set_lane = set(read(inp.R159)["lane"]["members"])
    old = read(inp.HOK_B71_CENSUS)
    for f in sorted(T.glob("01???")):
        code = f.name
        rows = {k: v for k, v in a.items() if v["code"] == code}
        kept = [k for k, v in rows.items() if v.get("block")]
        base = sum(
            x["code"] == code and not x["stop"] and k not in set_lane
            for k, x in old["lots"].items()
        )
        towns[code] = dict(
            name=read(inp.R159)["towns"][code]["name"],
            old=base,
            new=base + len(kept),
            restored=len(kept),
            area=sum(rows[k]["area"] for k in kept),
            flagged=len(rows),
            reserved=sum(v["scope"] == "lane 10" for v in rows.values()),
            wide=sum(bool(v.get("blocked")) for v in rows.values()),
            outcomes=collections.Counter(data["lot/" + k]["status"] for k in kept),
        )
    cpath = "docs/snowrecon_r160_census.json"
    c = read(cpath)
    prior = read(inp.R149)["parcels"]
    for k, x in a.items():
        if x["scope"] != "extension":
            continue
        if k in prior:
            x["depths"] = {s: v["depth"] for s, v in prior[k]["slivers"].items()}
            x["blocked"] = sorted(
                set(x["blocked"]) | {s for s, v in x["depths"].items() if v > 5}
            )
        if x["blocked"]:
            c["stops"][k] = x["blocked"]
        else:
            c["stops"].pop(k, None)
        for contacts in c["contacts"].values():
            if k in contacts:
                v = contacts[k]
                v.setdefault("priorScreen", v["screen"])
                v["screen"] = "/".join(x["blocked"]) or "eligible"
    write(cpath, c)
    delta = dict(
        towns=towns,
        lots=a,
        outcomes=data,
        newDEM=newdem,
        newRoad=newroad,
        disk=(T / "disk").read_text().splitlines(),
        pins={k: sha(files[k].read_bytes()) for k in sorted(used)},
    )
    write("docs/snowrecon_r160_slivers.json", delta)
