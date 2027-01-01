"""Run 153. Stage 1 uses the frozen Run 152 footprint and original grid."""

import os

os.environ.setdefault("SNOWRECON_SCRATCH", "/tmp/sr153")
from snowrecon_r152 import *

S = read("scripts/snowrecon_r153_scope.json")
T.mkdir(exist_ok=True, mode=0o700)
for suffix in ("", "_census", "_ledger"):
    p = T / ("r4" + suffix)
    if not p.exists():
        p.write_bytes(pinned(R4, "docs/snowrecon_hok_b71_r4" + suffix + ".json"))
    assert digest(p) == read(SCOPE152)["inputs"][p.name]
from snowrecon_r152_measure import *
import snowrecon_r152_measure as replay
import snowrecon_r152_report as rep
import snowrecon_hok_b71_r3 as r3

DEST = ROOT / "r153"
DEST.mkdir(exist_ok=True)
replay.DEST = rep.DEST = DEST
prior = read(inp.R152)
pins.update(prior["pins"])


def windows():
    if not (T / "seeds").exists():
        (T / "seeds").write_bytes(
            pinned(S["publishedLane6"], "docs/snowrecon_b71_r6_census.json")
        )
    raw = pinned(S["publishedLane6"], "docs/snowrecon_b71_r6_census.json")
    assert hashlib.sha256(raw).hexdigest() == S["seedHash"]
    rows = json.loads(raw)["seeds"]
    return sh.STRtree(
        [
            local(sh.force_2d(belt.shape(q["geometry"])))
            for x in rows
            for q in [x] + x["runs"] + x["lifts"]
        ]
    )


def controls():
    belt.guard()
    controls152()
    assert read(T / "controls") == prior["controls"]
    dump(T / "bounds", terrain.controls())


def first():
    c = read(T / "r4_census")
    w = windows()
    pool = {}
    for code in sorted(
        {code for i in S["pending"] for code in prior["results"][i]["towns"]}
    ):
        parse_one(code)
        pool.update(load("geom" + code))
    out = {}
    for i in S["pending"]:
        row = prior["results"][i]
        ids = [c["ids"][j] for j in c["groups"][int(i)]]
        parts = np.array([pool[j] for j in ids])
        assert not len(w.query(local(parts), predicate="dwithin", distance=50)[0]), i
        g = sh.union_all(parts)
        assert abs(local(g).area - row["area"]) < 1
        out[i] = g
    save("hok", out)
    print("clear", len(out))


def survey():
    c = read(T / "r4_census")
    for i, g in load("hok").items():
        f = T / ("audit" + i)
        if f.exists():
            continue
        belt.guard()
        keys = c["rows"][i]["keys"]
        missing = [k for k in keys if not path(k).exists()]
        assert acquire152(keys)
        z = measure(g, keys)
        x = prior["results"][i]
        assert z["fit"] == x["fit"], i
        assert z["trials"] == [
            {k: v for k, v in t.items() if k not in ("label", "base")}
            for t in x["trials"]
        ], i
        a, tf, _ = source(g, keys)
        mask = r3.geometry_mask(
            [core.to_metres(g, 3857)], a.shape, tf, all_touched=True, invert=True
        )
        v = dict(
            keys=keys,
            uncached=missing,
            empty=[k for k in keys if not path(k).stat().st_size],
            pixels=int(mask.sum()),
            void=int((mask & ~np.isfinite(a)).sum()),
            status="unresolved",
            reason=x["reason"],
            limit=x["limit"],
            margin=x["margin"],
            samples=[],
        )
        if z["trials"]:
            tracks = vote152(g, keys, z["fit"])
            assert json.loads(json.dumps(tracks)) == [
                {k: a for k, a in t.items() if k != "road"} for t in x["traces"]
            ]
            v["samples"] = tracks
            if any(t["status"].startswith("unresolved") for t in tracks):
                v["reason"] = "unresolved (void on route)"
            else:
                assert all(t["status"] == "return" for t in tracks)
                v.update(
                    status="fail",
                    reason="return",
                    limit=150,
                    margin=150 - max(t["median"] for t in tracks),
                )
        elif z["fit"].get("attempt"):
            t = attempt_void(z["fit"]["attempt"]["line"], keys)
            v["samples"] = [t]
            v["reason"] = (
                "unresolved (void on route)"
                if any(t[k] for k in ("lineVoid", "baseVoid", "corridorVoid"))
                else "no qualifying lift · partial terrain"
            )
        dump(f, v)
        print(i, v["reason"], v["void"], flush=True)
