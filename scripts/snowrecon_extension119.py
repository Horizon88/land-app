"""Offline ID, eastern OR and WA station replay. No inventory refresh."""

import json, itertools, hashlib
from pathlib import Path
from unittest.mock import patch
from snowrecon_grant118 import ROOT, US, df, read, save, SHARED

D = US / "extension119"
W = ROOT / ".west/extension119-scratch"
MARK = ".lane-extension119"


def remove(p, shared=SHARED):
    root = p.resolve()
    if (
        p.is_symlink()
        or any(
            root == s.resolve()
            or s.resolve() in root.parents
            or root in s.resolve().parents
            for s in shared
        )
        or not (p / MARK).is_file()
        or (p / MARK).is_symlink()
    ):
        raise ValueError("unsafe scratch")
    paths = list(p.rglob("*"))
    if any(q.is_symlink() or root not in q.resolve().parents for q in paths):
        raise ValueError("unsafe child")
    n = sum(q.stat().st_blocks * 512 for q in paths if q.is_file())
    import shutil

    shutil.rmtree(p)
    return n


def stage(label):
    before = df()
    if not W.exists():
        W.mkdir()
        (W / MARK).touch()
    n = remove(W)
    p = D / "disk.json"
    log = (
        read(p)
        if p.exists()
        else dict(
            shared=["~/.cache/snowrecon", "/tmp/sr74a", "/tmp/sr71", "/tmp/sr90a"],
            requests=[],
            events=[],
        )
    )
    log["events"].append(dict(stage=label, before=before, removed_bytes=n, after=df()))
    save(p, log)


import snowrecon_us_gates as us
from snowrecon_search_gate2 import floor_status
from pyproj import Geod
from functools import lru_cache

earth = Geod(ellps="WGS84")


def offline(name, url, *args, **kw):
    return (us.sl.CACHE / name).read_text()


@lru_cache(None)
def station(key):
    return us.annual(key)


def replay(lat, lon):
    with patch.object(us.sl, "fetch", offline):
        f = us.floor(lat, lon, 60)
        distances = sorted(
            (us.sl.distance((lat, lon), p), k, p)
            for k, (_, _, p) in us.inventory().items()
        )
        near = []
        for distance, k, (y, x) in distances:
            if not station(k):
                continue
            near.append(
                dict(id=k, km=distance, bearing=earth.inv(lon, lat, x, y)[0] % 360)
            )
            if len(near) >= max(7, f["n"]):
                break
        assert len([s for s in near if s["km"] <= 60]) == f["n"]
        return dict(
            lat=lat, lon=lon, n=f["n"], r2=f["r2"], floor_m=f["floor_m"], stations=near
        )


import shapely as sh
from shapely.ops import transform

from collections import Counter, defaultdict

from snowrecon_field102 import permitted_footprint
from snowrecon_screen118 import masks, fs, proxy, cal


def doc(s):
    return read(US / (s + ".json"))


def data(s):
    return read(ROOT / "data" / (s + ".json"))


def signature(f):
    return {k: f[k] for k in ("n", "r2", "floor_m")}


def station_ids(f):
    return sorted(
        s if isinstance(s, str) else s.get("id", s.get("station"))
        for s in f.get("stations", [])[: f["n"]]
    )


def alias(state, lots):
    return (
        state + "-" + hashlib.sha256(json.dumps(sorted(lots)).encode()).hexdigest()[:14]
    )


def retain(f, p90, native):
    return (
        f["n"] == 5
        and f["stations"][5]["km"] <= 65
        and ((native is not None and native >= 140) or (p90 is not None and p90 >= 130))
    )


def assemble():
    rows = {}
    missing = []

    def add(
        state,
        pr,
        lots,
        f,
        xy=None,
        p90=None,
        native=None,
        hold=None,
        kind="footprint",
        flags=None,
        ref=None,
    ):
        if (
            not f
            or f["n"] != 5
            and not (pr == 748 and f["status"] == "floor_near_miss")
        ):
            return
        lots = sorted(lots)
        if "lon" in f:
            xy = [f["lon"], f["lat"]]
        uid = alias(state, lots)
        if not xy:
            stations = station_ids(f)
            if stations:
                with patch.object(us.sl, "fetch", offline):
                    assert signature(
                        us.fitted([station(k) for k in stations])
                    ) == signature(f)
            missing.append(
                dict(
                    id=uid,
                    pr=pr,
                    fit=signature(f),
                    reason="missing_cache",
                    hold=hold,
                    p90=p90,
                    kind=kind,
                    ref=ref,
                    stations=stations,
                )
            )
            return
        x, y = xy
        a = replay(y, x)
        if signature(f) != signature(a) or (
            station_ids(f) and station_ids(f) != station_ids(a)
        ):
            raise ValueError((pr, uid, signature(a), signature(f)))
        key = (uid, tuple(xy))
        row = rows.setdefault(
            key,
            dict(
                id=uid,
                state=state,
                kind=kind,
                corner=xy,
                fit=a,
                refs=[],
                p90=None,
                native=None,
                hold=None,
                flags={},
                lots=lots,
            ),
        )
        assert signature(row["fit"]) == signature(f)
        row["refs"].append(dict(pr=pr, source=ref))
        for k, v in [("p90", p90), ("native", native)]:
            if v is not None:
                row[k] = max(row[k] or 0, v)
        if hold:
            row["hold"] = hold

        if flags:
            row["flags"].update(flags)

    land = doc("grant118/land")
    for v in doc("grant118/layouts"):
        keys = v["lots"]
        add(
            "OR",
            748,
            keys,
            v["fit"],
            p90=(v["proxy"] or {}).get("r_p90"),
            flags={k: {i: land[k][i] for i in ("built", "high_value")} for k in keys},
            ref="grant118/layouts",
        )
    corners = doc("rescreen106/blocks")
    wa = doc("rescreen106/corners")
    for k, v in doc("c68/register").items():
        if k in corners:
            x = corners[k]
            add(
                "WA",
                690,
                [k],
                x["fit"],
                v["centroid"][::-1],
                flags={i: wa[k].get(i) for i in ("improved", "high_value")},
                hold=(
                    "ownership_unverified"
                    if x["status"] == "ownership_unverified"
                    else None
                ),
                ref="rescreen106/blocks + c68/register",
            )
    ids = doc("id74/sites")
    holds = doc("id76/floor_near_miss")
    for k, v in holds["sites"].items():
        a = ids["sites"].get(k, ids["earlier"].get(k))
        add(
            "ID",
            573,
            a["lots"],
            v,
            p90=(
                a["historical_return_m"] * cal["p90"]
                if a.get("historical_return_m") is not None
                else None
            ),
            hold="multi_owner" if a.get("same_record") == False else None,
            ref="id74/sites",
        )
    for section in ["alternatives", "corridor_alternatives", "measured_holds"]:
        for k, v in holds[section].items():
            add(
                "ID",
                582,
                k.split("+"),
                v.get("fit", v),
                native=v.get("return_m"),
                ref="id76/" + section,
            )
    for k, v in doc("bitterroot80/near").items():
        if k.startswith("ID"):
            add("ID", 594, v["lots"], v["fit"], ref="bitterroot80/near")
    for k, v in doc("bitterroot80/report").items():
        if k.startswith("ID"):
            add(
                "ID",
                594,
                v["lots"],
                v.get("fit"),
                p90=v.get("s2_rank_m"),
                ref="bitterroot80/report",
            )
    for k, v in doc("rescreen106/diff").items():
        if not (v.get("fit") or {}).get("n") == 5:
            continue
        ix = [
            [q["fit"]["lon"], q["fit"]["lat"]]
            for q in doc("bitterroot80/report").values()
            if sorted(q.get("lots", [])) == sorted(v["ids"])
            and q.get("state") == "ID"
            and q.get("fit")
            and signature(v["fit"]) == signature(q["fit"])
        ]
        add(
            "ID",
            679,
            v["ids"],
            v["fit"],
            ix[0] if len(ix) == 1 else None,
            p90=v["coarse_m"] * cal["p90"] if v.get("coarse_m") is not None else None,
            hold=None if v["ownership"] == "single" else "ownership_unverified",
            ref="rescreen106/diff " + k.split("/")[0],
            flags=(
                {"single_record_comparison": True}
                if v["ownership"] == "single"
                else None
            ),
        )
    for k, v in doc("se103/layouts").items():
        add(
            "ID",
            672,
            v["ids"],
            v.get("fit"),
            p90=(
                v["terrain"]["best_m"] * cal["p90"]
                if (v.get("terrain") or {}).get("best_m") is not None
                else None
            ),
            ref="se103/layouts",
        )
    for k, v in doc("se103/peaks").items():
        add("ID", 672, [k], v.get("fit"), kind="corner", ref="se103/peaks")
    for c, g in data("id105/blocks").items():
        for v in g["layouts"]:
            t = v.get("terrain") or {}
            add(
                "ID",
                675,
                [c + "-" + str(n) for n in v["parts"]],
                t.get("fit"),
                p90=t.get("proxy_m"),
                hold="ownership_unverified",
                ref="id105/blocks",
            )
    for c, items in data("snowrecon_us_eor_mask/candidates").items():
        for v in items:
            add(
                "OR", 550, [c + "|" + v["lot"]], v.get("fit"), ref="eor_mask/candidates"
            )
    for pr, folder in [(623, "coverage88"), (638, "private90")]:
        src = "snowrecon_us_" + folder + "/"
        for c, g in data(src + "or-land")["groups"].items():
            for name, field in [
                ("lots", "whole"),
                ("checks", "fit"),
                ("layouts", "fit"),
            ]:
                for k, v in g[name].items():
                    add(
                        "OR",
                        pr,
                        [c + "|" + q for q in k.split("+")],
                        v.get(field),
                        ref=folder + "/" + name,
                    )
        for k, v in data(src + "OR-terrain").items():
            add(
                "OR",
                pr,
                [k[:5] + "|" + q for q in v["lots"]],
                v.get("fit"),
                p90=(
                    v["rank_m"] * cal["p90"] / cal["median"]
                    if v.get("rank_m") is not None
                    else None
                ),
                hold=(
                    "ownership_unverified"
                    if "unverified" in v.get("classification", "")
                    else None
                ),
                ref=folder + "/OR-terrain",
            )
    for pr, g in [
        (520, data("snowrecon_us_rank64/adjacency")["grant"]),
        (541, data("snowrecon_us_rank68/adjacency")["clusters"]["444+499"]),
    ]:
        for k, v in g["layouts"].items():
            lots = k.split("+")
            same = len({g["blocks"][q] for q in lots}) == 1
            add(
                "OR",
                pr,
                ["41023|" + q for q in lots],
                v.get("fit"),
                hold=(
                    None
                    if same and v["connected"]
                    else "multi_owner" if not same else "disconnected"
                ),
                ref="Grant adjacency",
            )
    orig = doc("east-or-evidence/index")["cards"]
    for x in doc("east-or/index")["rows"]:
        k = x["snowrecon_id"]
        if k in orig and k.split("-")[1] != "41025":
            add(
                "OR",
                200,
                [k.split("-")[1] + "|" + q for q in x["parcel"].split(" + ")],
                orig[k]["R0"],
                [x["lon"], x["lat"]],
                p90=x["return_15_25_m"] * cal["p90"],
                ref="east-or-evidence",
            )
    ranked = {x["snowrecon_id"]: x for x in doc("east-or/index")["rows"]}
    for k, x in data("snowrecon_us_interior80/summary")["near"].items():
        if "/EOR-" in k:
            code = k.split("/")[1]
            add(
                "OR",
                595,
                [
                    code.split("-")[1] + "|" + q
                    for q in ranked[code]["parcel"].split(" + ")
                ],
                x["fit"],
                ref="interior80/ranks",
            )
        if k.startswith("41"):
            add(
                "OR",
                595,
                [k[:5] + "|" + k.split("/")[1]],
                x["fit"],
                ref="interior80/near",
            )
    fill = {
        v["code"] + "-" + str(v["oid"]): v["code"] + "|" + v["lot"]
        for v in doc("king101/fill")
    }
    corrected = set()
    for k, v in data("snowrecon_us_overlap105/OR-diff").items():
        if not k.startswith("666:"):
            continue
        if (v.get("fit") or {}).get("n") == 5:
            corrected.update(v["lots"])
        add(
            "OR",
            674,
            [fill.get(a, a) for a in v["lots"]],
            v.get("fit"),
            hold="ownership_unverified",
            ref="overlap105/OR-diff",
        )
    east = doc("front117/east")["rows"]
    for src, pr in [("eor100", 662), ("king101", 666)]:
        records = doc("eor100/corners" if pr == 662 else "king101/fill")
        for r in east:
            if r["source"] != src:
                continue
            v = records[r["index"]]
            hold = r["status"] if r["status"] != "matching edge" else None
            add(
                "OR",
                pr,
                [r["county"] + "|" + v["lot"]],
                v.get("fit"),
                v.get("corner"),
                hold=hold,
                kind="corner",
                ref=src + " + front117/east",
            )
            if pr == 666 and (v.get("footprint") or {}).get("n") == 5:
                key = v["code"] + "-" + str(v["oid"])
                if key not in corrected:
                    add(
                        "OR",
                        666,
                        [fill[key]],
                        v["footprint"],
                        hold=hold,
                        ref="king101/fill",
                    )
    # Exact lot sets carry their public/resort exclusions across revisions.
    for row in rows.values():
        if row["state"] == "OR" and any(
            q.endswith(("|3N38000000100", "|204905-6400")) for q in row["lots"]
        ):
            row["hold"] = "resort or club land"
    bans = {
        x["id"]: x["hold"]
        for x in rows.values()
        if x["hold"] in ("multi_owner", "resort or club land")
    }
    for x in rows.values():
        x["hold"] = bans.get(x["id"], x["hold"])
    return list(rows.values()), missing


def role(same, edge, upper, drop):
    if not same or edge <= 0:
        return "no_layout"
    # Require at least one grid interval of newly supported rise/drop.
    if drop >= 10:
        return "return_lot"
    if upper >= 10:
        return "upper_lot"
    return "centroid_only"


def classify(fit, roles):
    if not roles or any(
        r["role"]
        != role(r["same_block"], r["edge_m"], r["upper_gain_m"], r["return_gain_m"])
        or r["role"] not in ("upper_lot", "return_lot")
        for r in roles
    ):
        return "centroid_only"
    return (
        "floor_via_extension" if floor_status(fit) == "qualified" else floor_status(fit)
    )


def changed(a, b):
    with patch.object(us.sl, "fetch", offline):
        inv = us.inventory()
        return dict(
            shift_m=earth.inv(a["lon"], a["lat"], b["lon"], b["lat"])[2],
            distances=[
                dict(
                    id=k,
                    before_km=us.sl.distance((a["lat"], a["lon"]), inv[k][2]),
                    after_km=us.sl.distance((b["lat"], b["lon"]), inv[k][2]),
                )
                for k in sorted(set(station_ids_all(a) + station_ids_all(b)))
            ],
        )


def station_ids_all(f):
    return [s["id"] for s in f["stations"]]


def grant_attempts(kept):
    raw = doc("grant118/recovered")
    land = doc("grant118/land")
    shapes = {k: sh.from_wkb(x["shape"]) for k, x in land.items()}
    graph = {k: g["members"] for g in doc("grant118/desk") for k in g["members"]}

    @lru_cache(None)
    def terrain(t):
        return proxy(sh.union_all([shapes[k] for k in t]))

    @lru_cache(None)
    def edge(k, j):
        return shapes[k].boundary.intersection(shapes[j].boundary).length

    # Replay the exact per-source public cuts before considering an addition.
    trees = masks()
    for k in sorted({k for r in kept for k in graph[r["lots"][0]]}):
        g = sh.from_wkb(raw[k]["shape"])
        p, details = permitted_footprint(
            g, {n: fs.clip(t, g.envelope.buffer(10)) for n, t in trees.items()}
        )
        assert p.equals(shapes[k]) and details == land[k]["layers"]
    for r in kept:
        base = set(r["lots"])
        pool = set(graph[min(base)]) - base
        assert not base & pool and all(set(graph[k]) == base | pool for k in base)
        for n in range(1, min(len(pool), 5 - len(base)) + 1):
            for added in itertools.combinations(sorted(pool), n):
                keys = tuple(sorted(base.union(added)))
                reached = {keys[0]}
                while True:
                    nxt = reached | {
                        k for k in keys if any(edge(k, j) > 0 for j in reached)
                    }
                    if nxt == reached:
                        break
                    reached = nxt
                if len(reached) < len(keys):
                    continue
                p = sh.union_all([shapes[k] for k in keys])
                center = transform(fs.ll, p).centroid
                f = replay(center.y, center.x)
                t = terrain(keys)
                roles = []
                for k in added:
                    without = terrain(tuple(j for j in keys if j != k))
                    if "return_m" not in without or "return_m" not in t:
                        break
                    shared = max(edge(k, j) for j in keys if j != k)
                    high = t["max_m"] - without["max_m"]
                    gain = t["return_m"] - without["return_m"]
                    roles.append(
                        dict(
                            lot=k,
                            same_block=True,
                            edge_m=shared,
                            upper_gain_m=high,
                            return_gain_m=gain,
                            role=role(True, shared, high, gain),
                            built=land[k]["built"],
                            high_value=land[k]["high_value"],
                        )
                    )
                status = (
                    classify(f, roles) if len(roles) == len(added) else "missing_cache"
                )
                yield dict(
                    parent=r["key"],
                    lots=keys,
                    roles=roles,
                    fit=f,
                    status=status,
                    corner=[f["lon"], f["lat"]],
                    terrain=t,
                    retained_p90=max(r["p90"], t.get("r_p90", 0)),
                    **changed(r["fit"], f)
                )


def reason(x):
    if x["hold"]:
        return x["hold"]
    if x["fit"]["n"] != 5:
        return "weak_fit"
    if x["fit"]["stations"][5]["km"] > 65:
        return "sixth_over_65_km"
    if not retain(x["fit"], x["p90"], x["native"]):
        return "terrain_unknown" if x["native"] == x["p90"] == None else "terrain_short"
    if x["kind"] == "corner":
        return "corner_only"
    return "check_edges"


def codes(state, lots):
    return [
        (
            k
            if k.startswith("G") and k[1:].isdigit() and len(k) == 5
            else alias(state, [k])
        )
        for k in lots
    ]


def historic(rows):
    idaho = doc("id74/sites")
    clear = doc("bitterroot80/neighbours")
    groups = data("snowrecon_us_private90/or-land")["groups"]
    for x in rows:
        if (
            x["reason"] != "check_edges"
            and not x["flags"].get("single_record_comparison")
        ) or x["refs"][0]["pr"] == 748:
            continue
        state = x["state"]
        x["reason"] = x["hold"] or "missing_cache"
        x["detail"] = (
            "No verified edge and footprint combination in the cached block ledger"
        )
        base = x["lots"]
        options = []
        if state == "ID":
            k = base[0]
            site = "NW-ID-" + k
            if site not in idaho["sites"]:
                for oid, v in clear.items():
                    ns = v["neighbours"]
                    if ns.get(oid, {}).get("pid") != k:
                        continue
                    edges = [
                        (n.get("boundary") or {}).get("shared_m", 0)
                        for j, n in ns.items()
                        if oid != j and n.get("same_block")
                    ]
                    x["detail"] = dict(neighbours=len(ns) - 1, same_block_edges_m=edges)
                    if not any(edges) and not x["hold"]:
                        x["reason"] = "no_layout"
                continue
            ledger = idaho["sites"][site]["ledger"]
            block = ledger[k]["block"]
            if block is None:
                continue
            others = [j for j, v in ledger.items() if j != k and v["block"] == block]
            x["detail"] = dict(neighbours=len(ledger) - 1, same_block=len(others))
            if not others:
                x["reason"] = "no_layout"
            for name, v in idaho["layouts"].items():
                lots = name.split("+")
                if (
                    site in v["parents"]
                    and k in lots
                    and 2 <= len(lots) <= 5
                    and set(lots) <= {k, *others}
                ):
                    if not v.get("fit"):
                        x.setdefault("unresolved", []).append(
                            dict(
                                lots=codes(state, lots),
                                reason="missing_cache",
                                prior=v["status"],
                            )
                        )
                    else:
                        options.append((lots, v["fit"], {}))
        elif state == "OR":
            c = base[0][:5]
            g = groups.get(c)
            ids = {j[6:] for j in base}
            if not g or not ids <= g["lots"].keys():
                continue
            blocks = {g["lots"][p]["block"] for p in ids}
            if None in blocks:
                continue
            if len(blocks) > 1:
                x["reason"] = "multi_owner"
                continue
            members = {j for j, v in g["lots"].items() if v["block"] in blocks}
            if ids == members:
                x["reason"] = "no_layout"
                x["detail"] = "All cached block members already included"

            def edge(i, j):
                return (
                    g["edges"].get(i, {}).get(j) or g["edges"].get(j, {}).get(i) or {}
                ).get("edge_m", 0)

            for name, v in g["layouts"].items():
                lots = set(name.split("+"))
                if not (ids < lots <= members and len(lots) <= 5 and v.get("fit")):
                    continue
                reached = {min(lots)}
                for _ in lots:
                    reached.update(
                        [i for i in lots if any(edge(i, j) > 0 for j in reached)]
                    )
                if reached != lots:
                    continue
                options.append(
                    (
                        [c + "|" + j for j in sorted(lots)],
                        v["fit"],
                        {
                            c + "|" + j: max(edge(i, j) for i in lots - {j})
                            for j in lots - ids
                        },
                    )
                )
        for lots, old, edges in options:
            f = replay(old["lat"], old["lon"])
            assert signature(f) == signature(old) and station_ids(f) == station_ids(old)
            x["reason"] = "archived_comparison"
            x["detail"] = (
                "No measured contribution for added lots. Station diagnostic only."
            )
            yield dict(
                parent=x["key"],
                lots=codes(state, lots),
                roles=[
                    dict(
                        lot=codes(state, [j])[0],
                        role="centroid_only",
                        edge_m=edges.get(j),
                        same_block=True,
                    )
                    for j in lots
                    if j not in base
                ],
                fit=f,
                status="centroid_only",
                corner=[f["lon"], f["lat"]],
                terrain={"status": "missing_cache"},
                retained_p90=x["p90"],
                **changed(x["fit"], f)
            )


def build():
    stage("start")
    rows, missing = assemble()
    rows.sort(key=lambda x: (x["hold"] == "resort or club land", x["state"], x["id"]))
    for x in rows:
        x["key"] = (
            x["id"]
            + "-"
            + hashlib.sha256(json.dumps(x["corner"]).encode()).hexdigest()[:10]
        )
        x["reason"] = reason(x)
        x["kept"] = x["reason"] == "check_edges"
    stage("population")
    kept = [r for r in rows if r["kept"] and r["refs"][0]["pr"] == 748]
    attempts = list(grant_attempts(kept)) + list(historic(rows))
    parents = {x["key"]: x for x in rows}
    for x in rows:
        x["lots"] = codes(x["state"], x["lots"])
        if x["reason"] == "check_edges":
            x["reason"] = "no_layout"
    for a in attempts:
        r = parents[a["parent"]]
        a["original"] = r["lots"]
        a["before"] = r["fit"]
        a["key"] = alias(r["state"], a["lots"])
        if r["refs"][0]["pr"] == 748:
            r["reason"] = "extension_checked"
        assert a["fit"]["n"] == 5
    save(D / "extensions.json", attempts)
    save(D / "population.json", rows)
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["id"]].append(row["key"])
    save(D / "layouts.json", grouped)
    save(D / "missing.json", missing)
    stage("extensions")
    print(
        len(rows),
        len(set(x["id"] for x in rows)),
        len(missing),
        Counter(x["reason"] for x in rows),
    )
    print(len(attempts), Counter(x["status"] for x in attempts))
    stage("terrain")


if __name__ == "__main__":
    build()
