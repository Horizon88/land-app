"""Two fixed Uonuma lines, the actual return endpoint and surveyed access."""

from snowrecon_b71_r24_road import *
import snowrecon_b71_r13_flow as flow
from snowrecon_b71_r18_route import mapped_routes, context18
from snowrecon_b71_r22_shrink import build


def pair():
    setup24()
    old = doc("b71_r22")
    k = "15225"
    group = [77706, 215897]
    p = shape22(k, group)
    site = v.geo(p)
    keys = v.tilekeys(site)
    src = v.source(site, [u for u in keys if locate20(u).is_file()])
    grid, tf, _ = v.r3.masked(site, *src[:2], 3)
    single = shape22(k, [215897])
    single_geo = v.geo(single)
    raw = v.source(single_geo, [u for u in v.tilekeys(single_geo) if locate20(u).is_file()])
    rows = []
    for i, (x, road) in enumerate(zip(old["pair"], read(D24 / "roads"))):
        trial = ret.trial(site, src, [x], False, 32654)[0]
        one = ret.trial(single_geo, raw, [x], False, 32654)[0]
        assert trial["drops"] == x["returnTrial"]["drops"]
        assert one["drops"] == old["shrink"][i]["returnTrial"]["drops"]
        descent = v.local(sh.LineString(trial["reference"]))
        lift = v.local(sh.LineString(x["line"]))
        cat = flow.a.route(
            np.where(v.r3.masked(site, *src[:2], 3)[2], grid, np.nan),
            tf,
            x["line"][1],
            trial["reference"][0],
        )
        if cat["feasible"]:
            cat["outside"] = v.local(sh.LineString(cat["path"])).difference(p).length
        role = {
            str(j): dict(
                lift=lift.intersection(pieces(k)[j]).length,
                descent=descent.intersection(pieces(k)[j]).length,
            )
            for j in group
        }
        rows.append(
            dict(
                id=x["id"] + "-" + str(i),
                members=[mapping(site)],
                trial=trial,
                point=x["line"][0],
                lift={
                    key: a
                    for key, a in x.items()
                    if key not in ("road", "upper", "returnTrial", "travel")
                },
                road=road,
                keys=keys,
                one=one["median"],
                roles=role,
                endGap=sh.Point(descent.coords[-1]).distance(sh.Point(lift.coords[0])),
                outside=descent.difference(p).length,
                topGap=sh.Point(descent.coords[0]).distance(sh.Point(lift.coords[-1])),
                upperCat=cat,
                travelDirect=x["travel"],
            )
        )
    print(
        "rows",
        [(x["endGap"], x["outside"], x["topGap"], x["upperCat"].keys()) for x in rows],
        flush=True,
    )
    write(D24 / "short", rows)
    if not (D24 / "network").exists():
        (D24 / "network").symlink_to(C / "chubu/network")
    mapped_routes(D24)


def hazards():
    setup24()
    rows = read(D24 / "routed")
    ways = pickle.loads((C / "chubu/local").read_bytes())
    context18(rows, ways, north15.previous.nearby(v.shape5(rows[0])), D24)
    for x in rows:
        route = x["route"]["gate"]
        print(route.keys(), flush=True)
        approach = v.access5(x)
        x["hits"] = [
            dict(
                lift=t.get("aerialway"),
                piste=t.get("piste:type"),
                length=approach.intersection(v.local(g)).length,
            )
            for i, t, g in ways
            if (t.get("piste:type") or t.get("aerialway")) and approach.intersects(v.local(g))
        ]
        with patch.multiple(flow, T=D24, path=locate20, acquire13=lambda keys: None):
            flow.audit(x)
        x["flow"] = read(D24 / ("flow" + x["id"]))
    write(D24 / "packet", rows)


if __name__ == "__main__":
    pair()
    hazards()
