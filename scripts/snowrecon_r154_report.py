"""Finalist replay and the backup frontier. No proposed lift or lead."""

from snowrecon_r154_audit import *


def frontier(online=False):
    rows = read(T / "resolved")
    gs = load("gs154")
    misses = []
    for i, z in rows.items():
        x = pending[i]
        if z.get("bound"):
            q = z["bound"]
            p = q["extrema"][0]
            alt = q["low"]
            kind = "gain ceiling"
            origin = "lowest tested endpoint only"
        elif x["margin"] is not None:
            q = x
            p = x["line"][0]
            alt = x["base_m"]
            kind = x["fit"]["reason"]
            origin = "diagnostic base only"
        else:
            continue
        misses.append(
            dict(
                id=i,
                block=i,
                normalized=q["margin"] / (q["limit"] or 30),
                reason=kind,
                origin=origin,
                point=p,
                elevation=alt,
                view=x["view"],
                town=x["towns"],
                outcome=z["status"],
                margin=q["margin"],
                limit=q["limit"],
            )
        )
    misses.sort(key=lambda x: (x["normalized"], x["id"]))
    picks = (
        misses[:20]
        + [x for x in misses if x["id"].startswith("T") and x not in misses[:20]][:3]
    )
    h = read(T / "r4_census")
    rep.DEST = replay.DEST = cache154
    manifest = {}
    cards = []
    for j, y in enumerate(picks):
        i = y["id"]
        x = pending[i]
        p = y["point"]
        if j < 10:
            assert measure(gs[i], x["keys"])["fit"] == x["fit"]
            if "bound" in rows[i]:
                assert endpoint_bound(gs[i], x) == rows[i]["bound"]
        y["snow"] = (
            live(p, y["elevation"])
            if i.startswith("T")
            else m.snow(
                p,
                y["elevation"],
                "Kamikawa" if p[0] > 141.6 else "Shiribeshi",
                depths([opp.snow.mesh_code(*p[::-1])]),
            )
        )
        with patch.object(belt, "guard", guard154):
            y["road"] = rep.road(p, manifest, online)
        g = gs[i]
        cards.append(
            dict(
                id=r.gid(g),
                block=i,
                town=" / ".join(y["town"]),
                count=len((h if i.startswith("H") else north153)["groups"][int(i[1:])]),
                geometry=sh.geometry.mapping(g),
                line=x.get("line"),
                extrema=rows[i].get("bound", {}).get("extrema"),
                **{k: v for k, v in y.items() if k not in ("id", "block", "town")}
            )
        )
        print(i, y["road"]["lower"], flush=True)
    travel(cards, [])
    for a, b in zip(cards, picks):
        b["travel"] = a["travel"]
    dump(
        T / "front",
        dict(
            cards=cards,
            frontier=picks[:20],
            honshu=picks[20:],
            replayed=[x["id"] for x in picks[:10]],
            roads=manifest,
        ),
    )


def isolation():
    ref = "c80bf453abdb4f8dcc4988e3e0889076fe6c3640"
    scope = json.loads(pinned(ref, "scripts/snowrecon_b71_r7_scope.json"))
    ledger7 = json.loads(pinned(ref, "docs/snowrecon_b71_r7_ledger.json"))
    rows = json.loads(pinned(scope["base"], "docs/snowrecon_b71_r6.json"))["cards"]
    windows7 = {x["id"]: x["window"] for x in rows if x["id"] in scope["windows"]}
    assert len(windows7) == 193
    assert {
        k: hashlib.sha256(
            json.dumps(v, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        for k, v in windows7.items()
    } == scope["windows"]
    w = sh.STRtree([local(belt.shape(x)) for x in windows7.values()])
    gs = {**{k: g for k, g in load("gs154").items() if k in pending}, **load("stage2")}
    gaps = {
        k: local(g).distance(w.geometries[w.nearest(local(g))]) for k, g in gs.items()
    }
    ours = set(ledger7["reserved"]) | set(load("stage2"))
    assert set(ledger7["reserved"]) == set(north153["ids"]) | set(baseline["hokHashes"])
    collision = ours.intersection(
        set(scope["windows"].values()) | set(ledger7["cover"]["lots"])
    )
    assert not collision and min(gaps.values()) > 0
    return dict(
        ref=ref,
        count=len(windows7),
        cover=len(ledger7["cover"]["lots"]),
        intersection=sorted(collision),
        bufferedGapM=gaps,
    )


def publish():
    c = read(inp.R154_CENSUS)
    d = read(T / "front")
    rows = read(T / "resolved")
    new = read(T / "niigata")
    card = new.pop("reference")
    d["cards"].insert(0, card)
    rows[card["block"]] = new
    manifest = {k: baseline["pins"][k] for i in pending for k in pending[i]["keys"]}
    manifest.update(d.pop("roads"))
    manifest.update(new.pop("pins"))
    for k, h in manifest.items():
        assert digest(path(k)) == h
    bypref = defaultdict(Counter)
    for code, v in c["towns"].items():
        bypref[code[:2]][
            v["reason"] if v["status"] == "no usable archive" else v["status"]
        ] += 1
    order = sorted(
        pending,
        key=lambda i: (
            rows[i]["status"] != "unresolved",
            -(
                rows[i]["evidence"]["relief"]
                if rows[i]["evidence"]["relief"] is not None
                else -1
            ),
            i,
        ),
    )
    for i in pending:
        x = pending[i]
        rows[i].update(diagnostic=x["fit"], view=x["view"])
    new.update(keys=c["lots"][card["block"]]["keys"], coverage=new["fit"]["coverage"])
    d.update(
        results=rows,
        order=order,
        summary=Counter(x["status"] for x in rows.values()),
        archiveGaps=bypref,
        lane7=isolation(),
        controls=read(T / "controls"),
        bounds=read(T / "bounds"),
        tsukioka=baseline["tsukioka"],
        kuroishi=baseline["results"]["T145"]["trials"][0]["median"],
        pins=manifest,
        dem5a=read(T / "five"),
        new=sorted(p.name for p in cache154.iterdir()),
        newSummary="西川町 stopped at 99.96777984866154% protected forest. 魚沼市 continued with a 9.458133104359725 m² strip under 0.367 m wide. None of 24,541 lift profiles qualified. Best cross-slope 32.51498607314384° against 8°. Boundary review remains open.",
    )
    print(d["summary"], len(manifest), Counter(k[:2] for k in d["new"]))
    dump(inp.R154, inp.stamped(inp.R154, d))


if __name__ == "__main__":
    publish()
