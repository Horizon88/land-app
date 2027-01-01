"""Synthesize survey evidence. Fail closed before publishing any new cover."""

from snowrecon_r152_measure import *
from snowrecon_r151_report import travel
from urllib.request import urlopen
from urllib.error import HTTPError, URLError

LANE = "7e018d77cc7cb8b0c486e09f2ead1457bf5a733c"


def overlap(c, s, ref=LANE):
    hashes = {
        c["ids"][j]
        for i in s["order"]
        if i not in s["blocked"]
        for j in c["groups"][int(i)]
    }
    assert hashlib.sha256("".join(sorted(hashes)).encode()).hexdigest() == s["scope"]
    raw = pinned(ref, "docs/snowrecon_hok_b71_r5.json")
    held = set(re.findall("[a-f0-9]{64}", raw.decode())) | set(s["lane5"])
    assert not hashes & held
    return dict(
        head=ref,
        digest=hashlib.sha256(raw).hexdigest(),
        reserved=len(held),
        intersection=[],
    )


def road(pt, manifest, online):
    p = local(sh.Point(pt))
    result = dict(exact=False, lower=0)
    best = math.inf
    for dist, k in sorted(
        (r3.h.window(k).distance(p), k) for k in m.road_keys(pt, 6000)
    ):
        if dist > best + 2:
            result.update(exact=True, lower=best)
            return result
        f = path(k)
        if not f.exists() and online and len(list(DEST.glob("16-*"))) < 300:
            belt.guard()
            for n in range(2):
                try:
                    with urlopen(few.b.scan.RDCL_URL.format(k), timeout=20) as response:
                        data = response.read()
                    assert json.loads(data)["type"] == "FeatureCollection"
                    break
                except HTTPError as e:
                    if e.code == 404:
                        data = b""
                        break
                    if e.code < 500 or n:
                        raise
                except (URLError, TimeoutError, ConnectionError):
                    if n:
                        raise
            f.write_bytes(data)
        if not f.exists():
            result.update(
                lower=max(0, dist - 2),
                gap=k,
                reason="z16 cap reached, distance unresolved",
            )
            return result
        manifest[k] = digest(f)
        for geom, kind in m.roads(k):
            gap = p.distance(geom)
            if gap < best:
                best = gap
                result.update(
                    m=gap,
                    kind=kind,
                    key=k,
                    point=list(geo(sh.ops.nearest_points(p, geom)[1]).coords[0]),
                    segment=sh.geometry.mapping(geo(geom)),
                )
    result.update(lower=min(5990, best), exact=best < 5990)
    return result


def normalized(t):
    return max(
        (150 - t["median"]) / 150, (135 - t["p25"]) / 135, (12 - t["votes"]) / 12, 0
    )


def front(c, l, results, manifest, online):
    candidates = []
    for run, rows in [(4, l["rows"]), (152, results)]:
        for i, x in rows.items():
            if x.get("reason" if run == 152 else "status") not in (
                "return",
                "partial DEM1A · return unresolved",
            ):
                continue
            t = min(x["trials"], key=normalized)
            row = c["rows"][i]
            candidates.append(
                dict(
                    block=i,
                    source=run,
                    outcome=x["status"],
                    normalized=normalized(t),
                    median=t["median"],
                    p25=t["p25"],
                    votes=t["votes"],
                    medianGap=150 - t["median"],
                    p25Gap=135 - t["p25"],
                    voteGap=12 - t["votes"],
                    snow=t["base"],
                    band=row["band"],
                    km=row["km"],
                    view=row["view"],
                    point=t["base"]["point"],
                    id=i,
                )
            )
    picks = sorted(candidates, key=lambda x: (x["normalized"], x["block"]))[:20]
    for j, x in enumerate(picks):
        i = x["block"]
        if j < 10 and x["source"] == 4:
            drops = l["replay"]["returns"][i]
            assert (
                np.median(drops) == x["median"] and np.percentile(drops, 25) == x["p25"]
            )
            x["replay"] = drops
        x["road"] = road(x["point"], manifest, online)
        print(i, x["median"], x["road"], flush=True)
    travel(picks, [])
    return picks


def covers(i, c, t, line, keys):
    from snowrecon_hok_b71_r2 import minimal

    seq = c["groups"][int(i)]
    ids = [c["ids"][j] for j in seq]
    pool = {}
    for code in c["rows"][i]["towns"]:
        pool.update(load("geom" + code))
    parts = np.array([pool[h] for h in ids])
    polys = local(parts)
    trans = {j: n for n, j in enumerate(seq)}
    edges = collections.defaultdict(set)
    for a, b in c["edges"]:
        if a in trans and b in trans:
            edges[trans[a]].add(trans[b])
            edges[trans[b]].add(trans[a])
    lift = local(sh.LineString(line["line"]))
    target = sh.GeometryCollection(
        [
            sh.Point(lift.coords[0]),
            lift.buffer(10, quad_segs=32),
            local(sh.LineString(t["reference"])),
        ]
    )
    hits = np.flatnonzero(sh.intersects(polys, target)).tolist()
    found, n, under, small = minimal(target, hits, polys, edges)
    options = []
    for ix in found:
        g = sh.union_all(parts[ix])
        trace = vote152(g, keys, dict(lines=[line]))[0]
        options.append(
            dict(
                lots=[ids[j] for j in ix], geometry=sh.geometry.mapping(g), trial=trace
            )
        )
    return dict(
        options=options, total=n, under=under, largestUnder=small, hits=len(hits)
    )


def verdict(i, z, c, g, manifest, online):
    f = z["fit"]
    reason = f.get("reason", f.get("pending"))
    limit = f.get("limit")
    if reason == "land":
        limit = 300 if f.get("constraint") == "short" else 10
    if reason == "cross":
        limit = m.free.lift.TBAR_MAX_CROSS
    if reason == "pitch":
        a = f["attempt"]
        limit = (
            0
            if -a["min_deg"] >= a["max_deg"] - m.free.lift.TBAR_MAX_PITCH
            else m.free.lift.TBAR_MAX_PITCH
        )
    z.update(
        reason=reason,
        limit=limit,
        margin=f.get("margin"),
        status="pending" if f.get("pending") or f.get("capped") else "fail",
    )
    if not z["trials"]:
        return
    keys = c["rows"][i]["keys"]
    checkpoint = T / ("replay" + i)
    if not checkpoint.exists():
        belt.guard()
        assert measure(g, keys) == dict(fit=f, trials=z["trials"])
        dump(checkpoint, vote152(g, keys, f))
    v = read(checkpoint)
    for trial in z["trials"]:
        t = v[trial["indices"][0]]
        assert abs(t["median"] - trial["median"]) < 1e-6
        trial.update(base=t["base"], label=t["label"])
    z["traces"] = v
    viable = [t for t in v if t["status"] in ("snow", "road pending")]
    best = min(viable or v, key=normalized)
    z.update(
        reason="return", limit=150, margin=150 - best["median"], index=best["index"]
    )
    if not viable and (
        f["coverage"] < 1 or any(t["status"].startswith("unresolved") for t in v)
    ):
        z.update(status="pending", reason="partial DEM1A · return unresolved")
    if viable:
        for t in viable:
            t["cover"] = covers(i, c, t, f["lines"][t["index"]], keys)
            t["road"] = road(t["base"]["point"], manifest, online)
            if t["status"] == "road pending":
                assert not t["cover"]["options"], ("dossier required", i)
        if all(t["status"] == "snow" for t in viable):
            b = best["base"]
            z.update(
                reason="live snow",
                limit=b["required"],
                margin=b["required"] - b["mesh"]["G02-12"],
            )
        else:
            z.update(reason="no cover ≤5 lots", limit=5, margin=None)


def build(online=False):
    c, l, s = read(T / "r4_census"), read(T / "r4_ledger"), read(SCOPE152)
    audit = overlap(c, s)
    gs = load("sites")
    skip = read(T / "skip")
    results = {}
    cards = []
    manifest = {}
    outer = read(T / "outer")
    prior = read(OUT)
    for i, z in outer.items():
        row = prior["rows"][int(i)]
        z.update(
            towns=row["towns"],
            uncached=[],
            emptyTiles=[k for k in row["keys"] if not path(k).stat().st_size],
        )
        for k in row["keys"]:
            assert digest(path(k)) == pins[k]
            manifest[k] = pins[k]
    additions = []
    byBand = collections.defaultdict(collections.Counter)
    for i in s["order"]:
        row = c["rows"][i]
        f = T / ("job" + i)
        if not f.exists():
            z = dict(status="unmeasured", reason=skip.get(i, "DEM budget"))
        else:
            z = read(f)
            for k in row["keys"]:
                manifest[k] = digest(path(k))
            g = gs[i]
            verdict(i, z, c, g, manifest, online)
            if z["trials"]:
                t = z["traces"][z["index"]]
                print(i, z["reason"], t["median"], t.get("road"), flush=True)
                if t.get("cover") and t["road"]["exact"] and t["road"]["m"] <= 1000:
                    for opt in t["cover"]["options"]:
                        v = opt["trial"]
                        if (
                            v["status"] == "snow"
                            and v["median"] >= 150
                            and v["p25"] >= 135
                        ):
                            additions.append(
                                dict(
                                    block=i,
                                    lots=opt["lots"],
                                    gate="live snow",
                                    gap=z["margin"],
                                )
                            )
                if t["reference"]:
                    cards.append(
                        dict(
                            id=r.gid(g),
                            block=i,
                            point=t["base"]["point"],
                            geometry=sh.geometry.mapping(g),
                            line=z["fit"]["lines"][t["index"]]["line"],
                            track=t["reference"],
                            median=t["median"],
                            p25=t["p25"],
                            votes=t["votes"],
                            count=len(c["groups"][int(i)]),
                            town=c["towns"][row["towns"][0]]["town"],
                        )
                    )
        if i in s["blocked"]:
            z["reservation"] = s["blocked"][i]
        if z["reason"] == "no verified archive":
            z["missingCodes"] = [
                code for code in row["towns"] if not (T / ("geom" + code)).exists()
            ]
        if z.get("fit", {}).get("pending"):
            z["diagnostic"] = z["reason"]
            z["reason"] = z["fit"]["pending"]
        z.update(
            band=row["band"],
            towns=row["towns"],
            lots=len(c["groups"][int(i)]),
            area=row["area"],
        )
        if z["status"] != "fail":
            byBand[row["band"]][z["reason"]] += 1
        results[i] = z
    assert len(results) == 2024
    expected = len(gs) - sum(x["status"] != "unmeasured" for x in results.values())
    if expected:
        first = next(i for i in gs if not (T / ("job" + i)).exists())
        assert (
            sum(not path(k).exists() for k in c["rows"][first]["keys"])
            + len(list(DEST.glob("17-*")))
            > 3000
        )
    frontier = front(c, l, results, manifest, online)
    travel(cards, [])
    for k in sorted(DEST.iterdir()):
        if k.name.startswith(("17-", "16-")):
            manifest[k.stem.replace("-", "/")] = digest(k)
    for x in cards:
        t = results[x["block"]]["traces"][results[x["block"]]["index"]]
        if "road" not in t:
            t["road"] = road(x["point"], manifest, online)
    d = dict(
        archives={
            f.name[-5:]: next(
                p["sha256"]
                for p in read("scripts/snowrecon_moj2026.json")
                if Path(p["url"]).name.startswith(f.name[-5:] + "-")
            )
            for f in sorted(T.glob("geom0*"))
        },
        scope=digest(SCOPE152),
        controls=read(T / "controls"),
        lane5=audit,
        outer=outer,
        results=results,
        prior=len(l["rows"]),
        cards=cards,
        frontier=frontier,
        summary=collections.Counter(x["status"] for x in results.values()),
        remainder=byBand,
        pins=manifest,
        new=sorted(f.name for f in DEST.iterdir()),
        append=additions,
    )
    print(d["summary"], len(cards), len(additions), flush=True)
    dump(inp.R152, inp.stamped(inp.R152, d))


if __name__ == "__main__":
    build("--online" in __import__("sys").argv)
