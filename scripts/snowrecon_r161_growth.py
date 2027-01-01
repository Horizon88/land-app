"""Enumerate connected additions without changing or clipping the seed sites."""

from snowrecon_r160_delta import (
    restore,
    read,
    inp,
    files,
    D,
    T,
    load,
    save,
    network,
    local,
    sh,
    np,
    m,
    bounds,
    test,
    write,
)
from snowrecon_r160 import collections
from snowrecon_r160_rules import measure
import re, subprocess, json

LANE = "fc3569844973025a26e43b6dd62cd969bef19958"


def excluded():
    out = set()
    for suffix in ("", "_forest", "_growth", "_ledger"):
        blob = subprocess.check_output(
            ["git", "show", LANE + ":docs/snowrecon_b71_r12" + suffix + ".json"]
        )
        if suffix == "_ledger":
            # Lane 12 publishes Run 160 hashes as exclusions, outside its own search.
            ledger = json.loads(blob)
            ledger.pop("run160")
            blob = json.dumps(ledger).encode()
        out.update(re.findall(r"[a-f0-9]{64}", blob.decode()))
    return out


def setup():
    d = restore()
    s = read("docs/snowrecon_r160_slivers.json")
    for k in s["newDEM"] + s["newRoad"]:
        files[k] = D / (k.replace("/", "-") + (".png" if k.startswith("17/") else ""))
    c = read("docs/snowrecon_r160_census.json")
    gs = {}
    codes = {}
    for f in sorted(T.glob("01???")):
        raw = load(f.name)
        gs.update(raw)
        codes.update(dict.fromkeys(raw, f.name))
    assert len(set(codes.values())) == 10
    return d, s, c, gs, codes


def controls():
    d, s, c, gs, codes = setup()
    results = m.replay_controls()
    results["otaruRoad"] = read(inp.OTARU_R142)["rows"][0]["road"]
    assert all(v == d["controls"][k] for k, v in results.items())
    tree, refs = network([k for k in d["pins"] if k.startswith("16/")], files)
    for i in d["replay"]:
        ids = [c["ids"][j] for j in c["members"][i]]
        z = local(sh.union_all([gs[k] for k in ids]))
        b = [bounds(local(gs[k])) for k in ids]
        h = max(x["hi"] for x in b) - min(x["lo"] for x in b)
        r = test(z, dict(bound=h), tree, refs)
        assert (
            abs(r["road"] - d["trials"][i]["road"]) < 1e-6
            and h == d["trials"][i]["actual"]
        )
        results[i] = [r["road"], h]
    write(T / "controls161", results)


def grow():
    d, s, c, gs, codes = setup()
    v = read(inp.R151_CENSUS)
    b = read(inp.HOK_B71_CENSUS)
    eligible = (
        set(v["ids"])
        | set(read(inp.HOK_B71_R4_CENSUS)["ids"])
        | {k for k, x in s["lots"].items() if x.get("block")}
    )
    banned = set(read(inp.R159)["lane"]["members"]) | excluded()
    eligible -= banned
    origins = {
        k: tuple(sorted(c["ids"][j] for j in c["members"][k]))
        for k in d["order"]
        if c["rows"][k]["count"] < 5
    }
    assert len(origins) == 146 and next(iter(origins)) == "O1-4-1474"
    ids = sorted(
        k
        for k in gs
        if codes[k] in {codes[y] for group in origins.values() for y in group}
    )
    geom = local(np.array([gs[k] for k in ids]))
    index = sh.STRtree(geom)
    contacts = {}

    def ring(k):
        if k in contacts:
            return contacts[k]
        a = local(gs[k])
        out = contacts[k] = {}
        for j in sorted(index.query(a, predicate="dwithin", distance=5)):
            y = ids[j]
            if k == y:
                continue
            other = geom[j]
            gap = a.distance(other)
            edge = a.boundary.intersection(other.boundary).length
            cut = a.intersection(other)
            over = measure(cut.area, cut.length, a.area)
            joined = edge > 0 or (cut.area > 0 and over["width"] <= 5)
            reason = (
                "eligible"
                if y in eligible
                else (
                    "reserved"
                    if y in banned
                    else b["lots"].get(y, {}).get("stop") or "outside eligible census"
                )
            )
            out[y] = dict(
                gap=gap,
                edge=edge,
                overlap=over,
                eligible=y in eligible,
                reason=reason,
                joined=joined,
            )
        return out

    parents = collections.defaultdict(list)
    for key, group in origins.items():
        level = {group}
        while level:
            following = set()
            for member in sorted(level):
                if member != group:
                    parents[member].append(key)
                for k in member:
                    for y, x in ring(k).items():
                        if (
                            len(member) < 5
                            and y not in member
                            and x["eligible"]
                            and x["joined"]
                        ):
                            following.add(tuple(sorted((*member, y))))
            level = following
    used = set(contacts)
    assert used.isdisjoint(banned) and all(codes[k].startswith("01") for k in used)
    old = {
        tuple(sorted(c["ids"][j] for j in group)): k
        for k, group in c["members"].items()
    }
    rows = [
        dict(members=group, parents=keys, prior=old.get(group))
        for group, keys in parents.items()
    ]
    print(
        len(origins),
        len(rows),
        len(used),
        sum(not x["prior"] for x in rows),
        sum("O1-4-1474" in x["parents"] for x in rows),
        flush=True,
    )
    write(
        T / "growth161",
        dict(
            controls=read(T / "controls161"),
            lane=LANE,
            origins=origins,
            contacts=contacts,
            rows=rows,
        ),
    )


def ceilings():
    from snowrecon_r160_native import keys

    d, s, c, gs, codes = setup()
    a = read(T / "growth161")
    samples = {k: bounds(local(gs[k])) for k in a["contacts"]}
    for x in a["rows"]:
        parts = [samples[k] for k in x["members"]]
        if any("lo" not in p for p in parts):
            x["status"] = "native coverage unresolved"
            continue
        x["bound"] = max(p["hi"] for p in parts) - min(p["lo"] for p in parts)
        x["status"] = "native relief ceiling" if x["bound"] < 145 else "replay"
        x["margin"] = 145 - x["bound"]
    print(collections.Counter(x["status"] for x in a["rows"]))
    print(
        [(x["prior"], x.get("bound")) for x in a["rows"] if "O1-4-1474" in x["parents"]]
    )
    print(len({k for v in samples.values() for k in v.get("missing", [])}))
    a["samples"] = samples
    write(T / "ceilings161", a)


def growth_test():
    from snowrecon_r160_proof import box, roadkeys

    d, s, c, gs, codes = setup()
    a = read(T / "ceilings161")
    cases = {}
    for i, x in enumerate(a["rows"]):
        if x["status"] == "replay":
            z = local(sh.union_all([gs[k] for k in x["members"]]))
            cases[i] = z
    from snowrecon_r160_native import keys, acquire, geo

    needed = sorted({k for z in cases.values() for k in keys(geo(z)) if k not in files})
    print("DEM", len(needed), flush=True)
    write(T / "growthKeys", needed)
    assert len(needed) <= 1200
    acquire(needed)
    ks = set(k for z in cases.values() for k in roadkeys(z))
    tree, refs = network(ks.intersection(files), files)
    gaps = {k: box(k) for k in ks if k not in files}
    for i, z in cases.items():
        x = a["rows"][i]
        b = z.buffer(-10)
        missing = [k for k, g in gaps.items() if b.distance(g) <= 1000]
        if missing:
            x.update(status="corridor unproven", missing=missing)
            continue
        y = test(z, x, tree, refs)
        x.update(status=y["status"], trial=y)
    print(collections.Counter(x["status"] for x in a["rows"]))
    write(T / "trials161", a)
