"""Per-corridor county evidence. Compare recorded fields only in memory."""

import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

import snowrecon_retry90 as r
import snowrecon_union90_idwa as u
from snowrecon_private91 import (
    GROUPS,
    D,
    W,
    edge,
    g,
    gate,
    m,
    private,
    read,
    save,
    sh,
    transform,
)
from snowrecon_rank_mt59 import width


def init():
    r.setup()
    g.D = D
    D.mkdir(exist_ok=True)
    if not (W / "shapes").exists():
        m.footprints()


def where(region):
    return D / region.replace(" ", "-")


def services(county):
    wa = county in u.casc.codes().values()
    if wa:
        if county in ("Snohomish", "Klickitat"):
            return g.SERV[county]
        return r.f.URL, "ORIG_PARCEL_ID", "", "", "VALUE_BLDG"
    if county in ("Boundary", "Bonner"):
        return g.SERV[county]
    url = u.parcel_url(county)
    field = m.source(county)[1].split(",")[0]
    if county == "Idaho":
        field = "PS_PAR_15"
    return (
        url,
        field,
        *{
            "Idaho": ("ML_OWNR_NM", "PS_TOT_VAL", "PS_IMP_VAL"),
            "Clearwater": ("Owner1,Owner2", "LastAsmVal", "Improvemen"),
            "Kootenai": ("Name", "Gross_Val", ""),
            "Valley": ("OWNER1,OWNER2", "VAL_TOTAL", "VAL_IMPVTS"),
            "Boise": ("OWNER1,OWNER2", "VAL_TOTAL", "VAL_IMPVTS"),
            "Camas": ("OWNER1,OWNER2", "VAL_TOTAL", "VAL_IMPVTS"),
            "Adams": ("", "PM_TOT_VAL", "PM_IMP_VAL"),
            "Elmore": ("", "PM_TOT_VAL", "PM_IMP_VAL"),
            "Blaine": ("Owner1,Owner2", "Ttl_MktVal", ""),
        }.get(county, ("", "", "")),
    )


def gather(region):
    dest = where(region)
    ranked = read(dest / "corridors.json")
    counties = u.counties()
    targets = defaultdict(list)
    for x in ranked:
        line = transform(edge.ll, sh.LineString(x["line"]))
        for name in GROUPS[region]:
            if line.intersects(counties[name][1]):
                targets[name].append((x["rank"], line))
    print(region, [(k, len(v)) for k, v in targets.items()], flush=True)

    def one(county):
        file = W / (county + ".contacts")
        if file.exists():
            return read(file)
        source = g.SERV[county] = services(county)
        data = {}
        trace = {}
        for rank, line in targets[county]:
            try:
                group = g.rows(
                    county,
                    geometryType="esriGeometryPolyline",
                    geometry=json.dumps({"paths": [list(line.coords)]}),
                )
                hits = {
                    i: p.intersection(line).length / line.length
                    for i, (p, _, _) in group.items()
                    if p.intersection(line).length > 0
                }
                trace[rank] = {"share": hits}
                data.update({i: group[i] for i in hits})
            except (ValueError, KeyError, OSError, AssertionError) as e:
                trace[rank] = {"share": {}, "hold": type(e).__name__}
        ledger = {}
        for i in list(data):
            try:
                links, extra = g.contacts(county, {i: data[i]})
                ledger[i] = links[i]
                data.update(extra)
            except (ValueError, KeyError, OSError, AssertionError) as e:
                ledger[i] = {"hold": type(e).__name__}
        groups = {
            i: sorted(j for j, (_, t, _) in data.items() if g.same(token, t))
            for i, (_, token, _) in data.items()
        }
        result = {
            "source": source[0],
            "traces": trace,
            "contacts": ledger,
            "groups": groups,
            "flags": {i: flags for i, (_, _, flags) in data.items()},
        }
        save(
            W / (county + ".geo91"),
            {i: sh.geometry.mapping(p) for i, (p, _, _) in data.items()},
        )
        save(file, result)
        print(county, len(ledger), len(data), flush=True)
        return result

    with ThreadPoolExecutor(3) as ex:
        data = dict(zip(targets, ex.map(one, targets)))
    save(dest / "contacts.json", data)


def screen(county):
    path = W / (county + ".screen")
    if path.exists():
        return read(path)
    g.SERV[county] = services(county)
    flags = read(W / (county + ".contacts"))["flags"]
    geo = read(W / (county + ".geo91"))
    lots = {i: (sh.geometry.shape(geo[i]), (), flags[i]) for i in geo}
    verified = set()
    if g.SERV[county][2]:
        for start in range(0, len(lots), 20):
            ids = list(lots)[start : start + 20]
            try:
                rows = g.roots(county, ids)
            except (ValueError, OSError, KeyError, AssertionError):
                continue
            for i, (p, t, f) in rows.items():
                if t and p.equals(lots[i][0]):
                    verified.add(i)
                    lots[i] = p, t, f
    checks = g.screen(
        "WA" if county in u.casc.codes().values() else "Bonner", lots, set()
    )
    for i, d in checks.items():
        d["affiliation_checked"] = i in verified
        d["record_match"] = None
    save(path, checks)
    print(county, len(checks), len(verified), flush=True)
    return checks


@lru_cache(None)
def base(wa):
    with u.fiona.open("zip://" + str(edge.mt.CACHE / "tl_2025_us_aiannh.zip")) as src:
        tribal = sh.STRtree(
            u.valid(
                [
                    sh.geometry.shape(x.geometry)
                    for x in src.filter(bbox=(-125, 41, -111, 50))
                ]
            )
        )
    inverse, fee = (
        (u.casc.inverse, u.casc.fees("WA")[0])
        if wa
        else (edge.ll, u.c.surfaces("ID")[1])
    )
    return {
        "tribal": tribal,
        "pad": sh.STRtree(u.valid([transform(inverse, x) for x in fee.geometries])),
    }


def layers(region):
    wa = region.endswith("Cascades")
    trees = dict(base(wa), sma=sh.STRtree(u.valid(u.source(W / ("sma-" + region)))))
    if not wa:
        trees["idl"] = sh.STRtree(u.valid(u.source(W / ("idl-" + region))))
    for county in GROUPS[region]:
        file = W / (county + ".cuts")
        src = W / (county + ".geo91")
        if file.exists() or not src.exists():
            continue
        output = {}
        for i, x in read(src).items():
            p = sh.geometry.shape(x)
            a = transform(edge.xy, p)
            cuts = {}
            metrics = {}
            for name, tree in trees.items():
                land = transform(edge.xy, u.mask(tree, p.envelope.buffer(0.001)))
                cut = a.difference(land) if name == "idl" else a.intersection(land)
                w = width(cut) if cut.area else 0
                depth = edge.ob.overlap(a, cut)["max_depth_m"] if cut.area else 0
                cuts[name] = cut, w, depth
                metrics[name] = {"area_m2": cut.area, "width_m": w, "depth_m": depth}
            try:
                geom = private.clip_lot(a, cuts).wkb_hex
            except ValueError:
                geom = None
            output[i] = {"layers": metrics, "geom": geom}
        save(file, output)
        print(county, len(output), flush=True)


def options(root, data):
    yield (root,)
    graph = defaultdict(set)
    for i, v in data["contacts"].items():
        if isinstance(v, list):
            for e in v:
                if e["lot"] in data["flags"] and e["same_record"] and e["shared_m"] > 0:
                    j = e["lot"]
                    graph[i].add(j)
                    graph[j].add(i)
    frontier = {frozenset([root])}
    for size in range(2, 6):
        frontier = {
            s | {j} for s in frontier for i in s for j in graph[i] if j not in s
        }
        yield from sorted(tuple(sorted(s)) for s in frontier)


def layouts(region):
    dest = where(region)
    traces = read(dest / "corridors.json")
    results = {}
    for county, data in read(dest / "contacts.json").items():
        cuts = read(W / (county + ".cuts"))
        polys = {i: sh.from_wkb(v["geom"]) for i, v in cuts.items() if v["geom"]}
        candidates = defaultdict(set)
        for rank, x in data["traces"].items():
            for i in x["share"]:
                for ids in options(i, data):
                    candidates[ids].add(int(rank))
        print(county, len(candidates), flush=True)
        for ids, ranks in sorted(candidates.items()):
            key = county + "-" + "+".join(ids)
            rec = results[key] = {"county": county, "ids": ids, "ranks": sorted(ranks)}
            if any(data["flags"][i]["public"] for i in ids):
                rec.update(status="public record")
                continue
            if not all(i in polys for i in ids):
                rec.update(status="boundary review")
                continue
            p = sh.union_all([polys[i] for i in ids])
            parts = [a for a in sh.get_parts(p) if a.area]
            if len(parts) != 1:
                rec.update(
                    status="fragmented footprint", parts_m2=[x.area for x in parts]
                )
                continue
            p = parts[0]
            missing = {
                str(rank): sh.LineString(traces[rank - 1]["line"]).difference(p).length
                for rank in sorted(ranks)
            }
            rec.update(outside_m=missing, area_m2=p.area)
            if min(missing.values()) > 0:
                rec.update(status="partial corridor")
                continue
            fit = r.f.fit(transform(edge.ll, p))
            rec.update(fit=fit, status=gate.floor_status(fit))
            if rec["status"] == "qualified" and any(
                isinstance(data["contacts"].get(i), dict) for i in ids
            ):
                rec["status"] = "adjacency pending"
    save(dest / "layouts.json", results)


def extend(county, ids):
    g.SERV[county] = services(county)
    file = W / (county + ".contacts")
    data = read(file)
    for i in ids:
        if i in data["contacts"]:
            continue
        try:
            links, _ = g.contacts(county, g.roots(county, [i]))
            data["contacts"][i] = links[i]
        except (ValueError, OSError, KeyError, AssertionError) as exc:
            data["contacts"][i] = {"hold": type(exc).__name__}
    save(file, data)


def complete(region):
    dest = where(region)
    layers(region)
    layouts(region)
    records = read(dest / "contacts.json")
    for county in records:
        ids = {
            i
            for row in read(dest / "layouts.json").values()
            if row["county"] == county and row["status"] == "qualified"
            for i in row["ids"]
        }
        extend(county, sorted(ids))
        records[county] = read(W / (county + ".contacts"))
        records[county]["screen"] = screen(county)
        for i, v in read(W / (county + ".cuts")).items():
            records[county]["flags"][i]["layers"] = v["layers"]
    save(dest / "contacts.json", records)
    layouts(region)


def supplement():
    codes = u.casc.codes()
    for path in W.glob("*.geo91"):
        county = path.stem
        dest = W / (county + ".totals")
        if services(county)[0] != r.f.URL or dest.exists():
            continue
        values = {}
        for ids in r.c.a.chunks(list(read(path)), 18):
            response = m.post(
                r.f.URL,
                where="ORIG_PARCEL_ID IN (" + ",".join(map(repr, ids)) + ")",
                outFields="ORIG_PARCEL_ID,COUNTY_NM,VALUE_BLDG,VALUE_LAND",
                returnGeometry="false",
                f="json",
            )
            for row in response["features"]:
                a = row["attributes"]
                if codes.get("53" + str(a["COUNTY_NM"]).zfill(3)) != county:
                    continue
                val, imp = a["VALUE_LAND"], a["VALUE_BLDG"]
                values[a["ORIG_PARCEL_ID"]] = (
                    None if None in (val, imp) else imp + val >= 1e6
                )
        print(county, len(values))
        save(dest, values)


if __name__ == "__main__":
    init()
    for region in sys.argv[1:] or list(GROUPS):
        if region != "Salmon":
            gather(region)
            complete(region)
    supplement()
