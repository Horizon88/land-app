"""Land and crossing ledger. Only aggregate counts go to the private cost file."""

from snowrecon_r150_a4 import *
import subprocess, csv
from snowrecon_r150_scope import lane4
from snowrecon_sweetgrass import overlap

SCOPE = "9d52cbbd"
PLAN = Path.home() / "snowrecon_private/r150_akaigawa_lookup_plan.csv"


def scope(d, keys):
    member = set(d["lots"]) | set(d["neighbours"])
    baseline = read(inp.HOK_B71_CENSUS)["lots"]
    frozen = json.loads(
        subprocess.check_output(
            ["git", "show", SCOPE + ":scripts/snowrecon_hok_b71_r3_scope.json"]
        )
    )
    assert member <= set(frozen["members"]) | set(frozen["contacts"])
    active = [i for i in keys & baseline.keys() if not baseline[i]["stop"]]
    print("active intersection", len(active), flush=True)
    assert not active
    return dict(head=SCOPE, intersection=len(active), checked=len(keys), lane4=lane4(keys))


def land():
    init()
    d = data()
    ids = list(survey.pp)
    geoms = project(np.array(list(survey.pp.values())))
    tree = sh.STRtree(geoms)
    byid = dict(zip(ids, geoms))
    site = sh.union_all([byid[k] for k in d["lots"]])
    groups = lines(d)
    base = set(d["lots"])
    keys = base | set(d["neighbours"])
    assert {ids[i] for i in tree.query(site, predicate="dwithin", distance=5)} == keys

    def cross(l):
        hits = {
            ids[j]: l.intersection(geoms[j]).length
            for j in tree.query(l, predicate="intersects")
        }
        return dict(
            parcels=dict(sorted(hits.items())),
            gap=l.difference(sh.union_all([byid[k] for k in hits])).length,
        )

    transect = cross(paths(d["choices"]["c"])["approach"])
    assert abs(transect["gap"] - 68.12127427718956) < 1e-7
    built = {
        i: d["parcels"][i]["m2"]["building"]
        for i in transect["parcels"]
        if d["parcels"][i]["m2"]["building"]
    }
    assert len(built) == 4
    crossed = {
        k: {n: cross(group[n]) for n in ("cat", "access")}
        for k, group in groups.items()
    }
    for group in crossed.values():
        assert set(group["cat"]["parcels"]) <= base | set(d["neighbours"])
        keys.update(group["access"]["parcels"])
    check = scope(d, keys)
    target = region()
    z = layers(target)
    local = pickle.loads((T / "local").read_bytes())
    structures = []
    development = []
    mapped = {"aerialway": 0.0, "piste:type": 0.0}
    for w, t, g in local:
        poly = (
            project(sh.make_valid(sh.Polygon(g)))
            if g.is_closed and len(g.coords) > 3
            else None
        )
        if poly is not None and t.get("building") not in (None, "no"):
            structures.append(poly)
        for name in mapped:
            if name in t:
                mapped[name] += site.intersection(project(g)).length
        if (
            t.get("development")
            or t.get("residential")
            or t.get("landuse") in ("construction", "residential")
        ):
            dist = site.distance(poly if poly is not None else project(g))
            if dist <= 500:
                development.append([w, dist])
    buildings = sh.union_all(structures)

    def density(g):
        return dict(
            count=sum(p.intersects(g) for p in structures),
            area=g.area,
            built=g.intersection(buildings).area,
            pct=100 * g.intersection(buildings).area / g.area,
        )

    ski = sorted(
        (site.distance(project(p)), name, site.intersection(project(p)).area)
        for name, p in old.resorts()
        if site.distance(project(p)) <= 15000
    )
    resort = dict(
        areas=ski,
        development=development,
        site=density(site),
        ring=density(site.buffer(500).difference(site)),
        **mapped
    )
    assert not any(t == "赤井川村" for _, t in few.b.japan.LISTED)
    parcels = {}
    for i in sorted(keys):
        p = byid[i]
        assert project(target).covers(p)
        m = {k: p.intersection(v).area for k, v in z.items()}
        m["building"] = p.intersection(buildings).area
        blocks = [k for k in ("hoan", "kokuyu", "A45", "building") if m[k]]
        depths = {
            k: max((v["max_depth_m"] for v in overlap(p, z[k])), default=0)
            for k in blocks
            if k in z
        }
        parcels[i] = dict(
            area=p.area,
            m2=m,
            depths=depths,
            blocks=blocks,
            kind="blocked" if blocks else "clearable",
            geometry=sh.geometry.mapping(survey.pp[i]),
        )
    assert all(parcels[i]["kind"] == "clearable" for i in base)
    refs = {
        few.c.digest(g): (row["所在"], row["地番"])
        for g, row in pickle.loads((T / "whole-01409").read_bytes())
    }
    counts = {}
    hazards = {}
    for k, group in crossed.items():

        def count(c):
            kk = base | {
                i for a in c.values() for i, m in a["parcels"].items() if m > 0
            }
            return len({refs[i] for i in kk})

        prevN = count(d["crossed"][k])
        assert prevN == d["counts"][k]["lookups"]
        n = count(group)
        counts[k] = dict(
            lookups=n,
            yen=330 * n,
            previous=prevN,
            delta=n - prevN,
            deltaYen=330 * (n - prevN),
            mapNeeded=group["access"]["gap"] > 1e-6,
            mapFee=360,
        )
        hazards[k] = {
            n: {
                name: (
                    bool(v.intersects(l)) if n == "base" else l.intersection(v).length
                )
                for name, v in z.items()
                if name in ("A30a5", "A3325")
            }
            for n, l in groups[k].items()
        }
    print(counts, resort, flush=True)
    print(
        [
            (k, {n: (len(v["parcels"]), v["gap"]) for n, v in g.items()})
            for k, g in crossed.items()
        ]
    )
    dump(
        T / "land",
        dict(
            parcels=parcels,
            counts=counts,
            crossed=crossed,
            baseline=dict(gap=transect["gap"], built=built),
            scope=check,
            hazards=hazards,
            resort=resort,
        ),
    )


def private(cost):
    PLAN.parent.mkdir(mode=0o700, exist_ok=True)
    with PLAN.open("w") as f:
        os.chmod(PLAN, 0o600)
        writer = csv.writer(f)
        writer.writerow(["scenario", "lookups", "yen", "map_yen_each"])
        for k, v in cost.items():
            writer.writerow([k, v["lookups"], v["yen"], v["mapFee"]])


if __name__ == "__main__":
    land()
