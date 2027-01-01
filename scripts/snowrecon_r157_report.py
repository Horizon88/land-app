"""Publish the no-fit backup only. A possible fit requires separate route review."""

from snowrecon_r157_search import *
from snowrecon_r151_report import travel


def lane9(parcels):
    head = "ab2e541e0b4486580a78673b77f689722f545aa6"
    pins = {}
    held = set()
    for name in ("r8_lots", "r9_ledger", "r9_windows"):
        blob = pinned(head, "docs/snowrecon_b71_" + name + ".json")
        pins[name] = hashlib.sha256(blob).hexdigest()
        held.update(re.findall(r"[a-f0-9]{64}", blob.decode()))
    windows = json.loads(blob)["rows"]
    tree = sh.STRtree([sh.geometry.shape(x["window"]) for x in windows.values()])
    conflicts = set(parcels) & held
    conflicts.update(
        k for k in parcels if len(tree.query(pool[k], predicate="intersects"))
    )
    assert not conflicts, conflicts
    return dict(
        head=head,
        pins=pins,
        windows=len(windows),
        checked=len(parcels),
        intersection=[],
    )


def report():
    rows = {}
    groups = {
        "growth": scope157["growth"],
        **{i: v["sets"] for i, v in frozen["blocks"].items()},
    }
    label = {k: i for i, v in groups.items() for k in v}
    for k, lots in jobs.items():
        x = read(T / ("audit-" + k))
        assert not x.get("candidate")
        assert x.get("component", {}).get("gain", 0) < 75
        # Cross-check the ordered sweep against the first independent batch.
        if (T / k).exists():
            assert all(x[j] == v for j, v in read(T / k).items())
        x.update(
            group=label[k],
            lots=lots,
            status="unresolved" if x["voids"] else "fail",
            crb="untested · no lift",
        )
        if "component" in x:
            x.update(limit="gain", margin=80 - x["component"]["gain"])
        elif x.get("diameter", 0) < 300:
            x.update(limit="inset diameter", margin=300 - x.get("diameter", 0))
        else:
            x.update(limit="no length-eligible pair in one component", eligiblePairs=0)
        rows[k] = x

    def ranked(v):
        return sorted(
            (k for k in v if "component" in rows[k] and not rows[k]["voids"]),
            key=lambda k: (rows[k]["margin"], len(jobs[k]), k),
        )

    ids = [next(iter(rows))]
    for v in groups.values():
        ids.extend(ranked(v)[:10])
        ids.append(
            max(
                (
                    k
                    for k in v
                    if "fine" in rows[k]
                    and not rows[k]["voids"]
                    and 300 <= rows[k]["fine"]["length"] <= 1200
                ),
                key=lambda k: (rows[k]["fine"]["gain"], -len(jobs[k])),
            )
        )
    ids.extend(ranked(rows)[:10])
    ids.extend(
        sorted(
            (
                k
                for k, x in rows.items()
                if x.get("fine", {}).get("first") == "gain" and not x["voids"]
            ),
            key=lambda k: 80 - rows[k]["fine"]["gain"],
        )[:10]
    )
    ids = list(dict.fromkeys(ids))
    manifest = {
        k: digest(path(k))
        for k in set(k for lots in jobs.values() for k in keys(union(lots)))
        if path(k).exists()
    }
    cards = []
    rep.DEST = replay.DEST = ROOT / "r157"

    def guard():
        guard154()
        assert len(list(rep.DEST.glob("16-*"))) < 200

    for k in ids:
        x = rows[k]
        g = union(x["lots"])
        raw.cache_clear()
        m.load.cache_clear()
        trial = refine(g)
        assert all(x[j] == v for j, v in trial.items())
        p = x.get("component", x["fine"])
        pt = p["line"][0]
        with patch.object(belt, "guard", guard):
            road = rep.road(pt, manifest, True)
        print(k[:8], road["lower"], flush=True)
        z, tf, inside = r3.masked(g, *raw(m.lidar.tile_bounds(g, 17))[:2], 3)
        slope = np.degrees(np.arctan(np.hypot(*np.gradient(z, 3))))
        mask = inside & (slope > 35)
        x.update(
            road=road,
            steepShare=int(mask.sum()) / int((inside & np.isfinite(slope)).sum()),
            longestM=float(m.lidar.terrain.steep_runs(z, mask, 3)[0]),
        )
        cards.append(dict(id=k, point=pt))
    travel(cards, [])
    for c0 in cards:
        rows[c0["id"]]["travel"] = c0["travel"]
    for f in rep.DEST.glob("17-*.png"):
        manifest[f.stem.replace("-", "/")] = digest(f)
    out = read(T / "land")
    out["lane9"] = lane9(out["parcels"])
    out.update(
        rows=rows,
        order=ids,
        controls=read(T / "valid"),
        pins=manifest,
        reserve=frozen["reserve"],
        intersection=[],
        holds=prior156["holds"],
        archiveDecision=prior156["archiveDecision"],
        downloads={
            z: sorted(f.name for f in rep.DEST.glob(z + "-*")) for z in ("16", "17")
        },
    )
    print(Counter(x["limit"] for x in rows.values()), len(ids), len(manifest))
    dump(inp.R157, inp.stamped(inp.R157, out))


if __name__ == "__main__":
    report()
