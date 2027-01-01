"""Assemble only aggregate public evidence. Held layouts never enter claims."""

from next94 import *
from native92 import geos, stem
from publish88 import decision
from rule94 import classify, record, building
from aff81 import ut63
from check_snowrecon_story import safe

D94 = Path("data/ut94")
PAIR = "UT|Cache|16-012-0001+16-012-0004"


def chain(t):
    local, terminal = read(t / "roads" / (PAIR.split("|")[-1] + ".path"))["segments"]
    layers = read(t / "plow")
    assert layers[0]["features"] == layers[1]["features"]
    proj = project(4326, 32612)
    road = transform(proj, sh.LineString(local["line"]))
    # #445 alignment test, de-duplicated across repeated features and layers.
    segments = [
        part
        for f in layers[0]["features"]
        for part in sh.get_parts(
            road.intersection(
                transform(proj, sh.geometry.shape(f["geometry"])).buffer(12)
            )
        )
        if part.length >= 50
    ]
    spans = [
        sorted(road.project(sh.Point(part.coords[i])) for i in (0, -1))
        for part in segments
    ]
    assert all(abs(b - a - part.length) < 0.01 for (a, b), part in zip(spans, segments))
    aligned = sh.union_all([sh.LineString([(a, 0), (b, 0)]) for a, b in spans])
    patents = ut63.patents(read(t / "title")["survey"]["sections"])
    return dict(
        local_m=road.length,
        udot_m=terminal["length_m"],
        aligned_m=aligned.length,
        unmatched_m=road.length - aligned.length,
        glo_snapshot=patents["snapshot"],
        sections=len(patents["sections"]),
        hits=sum(a["snapshot_hits"] for a in patents["sections"].values()),
    )


def records():
    a = read(W / "match94")
    refs = [a["excluded_reference"]]
    for g in a["areas"].values():
        refs.extend(g[k] for k in ["cache", "weber"] if k in g)
    runs = read(W / "runs94")
    for g in runs.values():
        refs.extend(g[k] for k in ["Cache", "Weber"] if k in g)
    alternate = read(W / "alternate")
    refs.extend(a["new"] for a in alternate if "new" in a)
    state = classify(refs)
    b = read(W / "building94")
    for i, r in b.items():
        r.update(old["new_cache"]["indicators"][i])
        r["built_on"] = building(r)
    result = record(state, b, lambda: old["options"][PAIR]["status"])
    assert state == "unresolved"
    t = W / "title91"
    access = read(t / "access")
    info = [
        old["lots"][k]["blocks"][k.split("|")[-1]]
        for k in old["options"][PAIR]["parts"]
    ]
    assert info[0] == info[1] and info[0]["block"] is not None
    result.update(
        comparison=a,
        runs=runs,
        alternate=alternate,
        block=info[0]["block"],
        kind=info[0]["kind"],
        checks=dict(
            approach=chain(t),
            map_hits={k: v["hits"] for k, v in read(t / "title").items()},
            easements={k: v["pct"] for k, v in read(t / "ce").items()},
            winter={
                k: access[k]
                for k in ("total_m", "unknown_m", "legal", "winter", "terminal")
            },
            crossings=len(access["crossings"]),
            sale=read(t / "sale"),
        ),
    )
    return result


def document():
    pair = records()
    logs = {}
    for label, path in [
        ("north", W / "north"),
        ("plateau", W / "plateau"),
        ("south", W),
    ]:
        if not path.exists() or not (path / "root").exists():
            continue
        log = {k: (path / k).read_text().split() for k in ["root", "df", "before"]}
        assert (
            len(log["root"]) == len(log["df"])
            and min(map(int, log["before"])) >= 6 * 2**20
        )
        logs[label] = dict(
            log, **meter(path), blocked=len(log["root"]) - len(log["before"])
        )
    windows = []
    for a in pending:
        m = {k: a[k] for k in ["index", "group", "county", "source_sha256"]}
        i = m["index"]
        f = W / f"region-{i}.gz"
        if f.exists():
            v = read(f)
            assert v["source_sha256"] == a["source_sha256"]
            m.update(
                {
                    k: v[k]
                    for k in (
                        "origins",
                        "s2",
                        "s3",
                        "status",
                        "shortfalls",
                        "dem_sha256",
                    )
                }
            )
        else:
            err = tile(jobs[i]).with_suffix(".error")
            m["status"] = err.read_text() if err.exists() else "pending budget"
        windows.append(m)
    detail = {}
    opts = {}
    chosen = []
    flags = {"checks": {}}
    if read(W / "anchors.gz"):
        flags = read(W / "flags")
        op = read(W / "operating")
        detail = {
            k: dict(
                read(stem(k)), identity=flags["checks"][k]["identity"], operating=op[k]
            )
            for k in sorted(geos())
        }
        opts = read(W / "options")
        chosen = read(W / "chosen")
        for k, v in opts.items():
            v["candidate"] = False
            if k not in chosen:
                if v["status"] == "qualified":
                    v["status"] = (
                        "pending native cap" if v["land"] == "unresolved" else v["land"]
                    )
                continue
            l = read(stem(k).with_suffix(".lidar"))
            v.update(
                lidar=l,
                travel=read(W / "travel")[k],
                status=decision(l, v, detail) if "inputs" in l else "pending_lidar",
            )
            assert v["status"] != "pass"
    approaches = read(W / "approaches")
    evidence = read(W / "eagle")
    excluded_here = {}
    for k, v in opts.items():
        v.setdefault("travel", approaches[k])
        proof = evidence.get(k, {})
        if proof.get("runs") and proof.get("lifts"):
            assert k not in chosen
            excluded_here[k] = proof
            v.update(
                terrain_status=v["status"],
                status=gate.EXCLUDED,
                land=gate.EXCLUDED,
                reason=f"Eagle Point · {proof['runs']} operating runs and {proof['lifts']} lift intersect the lot",
            )
            detail[k]["land"] = flags["checks"][k]["land"] = gate.EXCLUDED
            v.setdefault("fit", detail[k]["fit"])
    opts = dict(sorted(opts.items(), key=lambda kv: kv[0] in excluded_here))
    ranges = read(W / "selected")
    for g, r in ranges.items():
        rows = [m for m in windows if m["group"] == g]
        anchors = {k for x in r["rows"] for k, y in x["hits"].items() if y == "check"}
        for row in r["rows"]:
            for key in excluded_here.keys() & row["hits"].keys():
                row["hits"][key] = gate.EXCLUDED
        r["rows"].sort(key=lambda x: gate.EXCLUDED in x["hits"].values())
        r.update(
            windows=len(rows),
            coverage=dict(Counter(x["status"] for x in rows)),
            anchors=sorted(anchors),
            measured=[
                k
                for k, v in opts.items()
                if anchors.intersection(v["parts"]) and "inputs" in v.get("lidar", {})
            ],
            **{k: sum(x.get(k, 0) for x in rows) for k in ("origins", "s2", "s3")},
        )
    slots = read(W / "slots")
    for k in list(slots) + old["options"][PAIR]["parts"]:
        detail[k] = old["lots"][k]
        flags["checks"][k] = old["flags"]["checks"][k]
    for k, built in read(W / "built94").items():
        flags["checks"][k]["flags"]["built"] = built
    near = {}
    for k, v in old["options"].items():
        if "near" not in v["status"]:
            continue
        floor = v["status"] == "floor_near_miss"
        near[k] = dict(
            fit=v["fit"],
            gate="r2" if floor else "capacity_days",
            shortfall=(
                0.4 - v["fit"]["r2"]
                if floor
                else -v["lidar"]["gates"]["capacity"]["margin"]
            ),
            candidate=False,
            status=v["status"],
            discretion=False,
        )
    # Keep every matched contact visible, including jurisdictions with no comparable identity fields.
    extensions = read(W / "extension") if read(W / "anchors.gz") else {}
    for key in sorted(set(detail) - set(old["lots"])):
        if flags["checks"][key]["identity"] == "ownership_unverified":
            for edge in detail[key]["neighbours"]:
                if edge["connected"] and edge["private"] and edge["parcel"]:
                    neighbor = "UT|" + edge["county"] + "|" + edge["parcel"]
                    extensions.setdefault(key, {}).setdefault(
                        neighbor,
                        (
                            gate.EXCLUDED
                            if neighbor in select92.blocked
                            or edge["parcel"] in select92.blocked
                            else "ownership_unverified"
                        ),
                    )
    ruby = {k: read(W / k) for k in ("ops", "pages", "land", "sale")}
    out = dict(
        pair=pair,
        ruby=ruby,
        near=near,
        windows=windows,
        ranges=ranges,
        options={PAIR: old["options"][PAIR], **slots, **opts},
        chosen=[PAIR, *slots, *chosen],
        slots=list(slots),
        lots=detail,
        flags=flags,
        extension=extensions,
        claims=[],
        candidates=[],
        excluded={
            **old["excluded"],
            "Eagle Point operating runs and lifts": [
                k.split("|")[-1] for k in excluded_here
            ],
        },
    )
    safe(out)
    write(D94 / "review.json", out)
    write(D94 / "disk.json", logs)
    print(
        [
            (g, r["coverage"], len(r["rows"]), len(r["measured"]))
            for g, r in ranges.items()
        ],
        Counter(v["status"] for v in opts.values()),
    )


if __name__ == "__main__":
    document()
