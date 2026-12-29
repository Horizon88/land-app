"""Compare paired MLIT normals. No search, hand-off or admission writes."""
import argparse
from collections import Counter
import json

import snowrecon_floor_check as audit
import snowrecon_inputs as inputs
import snowrecon_opportunity as grid
import snowrecon_snowline as snow

LINE = "data/snowrecon_snowline.json"
SOURCES = ("G02-12", "G02-22")
PRIORITY = "ニセコ町 倶知安町 留寿都村 赤井川村 富良野市 上富良野町 美瑛町 中富良野町 占冠村".split()


def fit_sources(write=False):
    path = inputs.ROOT / LINE
    data = json.loads(path.read_bytes())
    regions = data["regions"]
    target = snow.calibrate({"McCall": snow.fit(regions["McCall"]["stations"])})
    if target != data["calibration"]["D_star"]:
        raise ValueError("Idaho anchor changed")
    audits = inputs.cached_payload(inputs.AUDIT)["regions"]
    codes = {s["mesh_code"] for n in snow.MESH_REGIONS for s in regions[n]["stations"]}
    codes.update(a[level + "_cell"] for n in snow.MESH_REGIONS
                 for a in audits[n]["areas"] for level in ("base", "top"))
    fits = {}
    for source in SOURCES:
        depths = grid.depths(codes, True, source=source)
        if codes - depths.keys():
            raise ValueError(f"missing calibration cells {codes - depths.keys()}")
        fits[source] = {}
        for name in sorted(snow.MESH_REGIONS):
            stations = [dict(s, mesh_max_cm=depths[s["mesh_code"]]) for s in regions[name]["stations"]]
            fit = snow.fit_mesh(stations, target, source=source)
            areas = []
            for old in audits[name]["areas"]:
                a = old.copy()
                for level in ("base", "top"):
                    cm = depths[a[level + "_cell"]]
                    a[level + "_mesh_cm"] = cm
                    a[level + "_verdict"] = audit.assess(a[level + "_m"], cm, fit)
                if source == snow.MESH_SRC and a != old:
                    raise ValueError("operator audit changed " + a["osm"])
                areas.append(a)
            summary = audit.summary(areas, [], False)
            fit["floor_v2"] = snow.operator_fit(dict(areas=areas, threshold=fit["mesh_cm_star"],
                se=fit["mesh_se_cm"], basis="mesh_cm", floor_suspect=summary["floor_suspect"]))
            if source == snow.MESH_SRC and fit != regions[name]:
                raise ValueError(f"legacy fit changed {name}: {[k for k in fit if fit[k] != regions[name].get(k)]}")
            fits[source][name] = fit
    if write:
        data["regions_g02_22"] = fits["G02-22"]
        path.write_text(json.dumps(data, indent=1, allow_nan=False)+"\n")
    for name, f in fits["G02-22"].items():
        print(name, f["n"], f["mesh_cm_star"], f["mesh_se_cm"], f["floor_v2"])
    return fits


def compare(source, fit, cm):
    if fit["mesh_src"] != source:
        raise ValueError("mixed snow source")
    return {v: snow.verdict(cm, threshold, se)
            for v, (_, threshold, se) in snow.floor_fields(fit).items()}


def flip(old, new):
    if not old or not new:
        return "unavailable"
    return "same" if old == new else old + "→" + new


def samples():
    from snowrecon_batch import ID_BOOK, lot_key
    from snowrecon_policy_report import floor_scenarios
    plots = inputs.cached_payload(inputs.BATCH)["plots"]
    report = inputs.cached_payload(inputs.POLICY_REPORT)
    for pid, status, name, version in floor_scenarios(report, plots):
        p = plots[pid]
        yield dict(id=pid, town=p["municipality"], region=name, version=version,
                   cell=snow.mesh_code(*p["run"][-1][::-1]), recorded=p["floor"],
                   status=status)
    bases = json.loads((inputs.ROOT / inputs.FLOOR_BASES).read_bytes())
    book = json.loads(ID_BOOK.read_bytes())
    lifts = inputs.cached_payload(inputs.TBAR_DECISION)
    for key in sorted({k for s in lifts["scenarios"] for k in s["added"]}):
        row = lifts["rows"][key]
        h = lot_key(dict(municipality=row["town"], parcels=row["map"]["parcels"]))
        pid, = [p for p, digest in book.items() if digest == h]
        if row["dem"] != bases[key]["dem"]:
            raise ValueError("changed lift terrain")
        yield dict(id=pid, town=row["town"], region="Shiribeshi", version="v1",
                   cell=bases[key]["cell"], recorded="pass", status="conditional")
    for r in inputs.cached_payload(inputs.RETURN_SCALE)["history"]:
        if r["stop"] != "floor":
            continue
        key = r["row"] if r["run"] == 78 else f'{r["run"]}/{r["town"]}/{r["row"]}'
        pin = bases[key]
        if pin.get("parent_of"):
            if bases[pin["parent_of"]]["cell"] != pin["cell"]:
                raise ValueError("parent floor is inherited from trim")
        elif pin["dem"] != r["dem"]:
            raise ValueError("changed near-miss terrain")
        yield dict(id=f'{r["run"]} · {r.get("kind", "base")} {str(r["row"])[:12]}', town=r["town"],
                   region="North44" if r["run"] == 73 else "Shiribeshi", version="v1",
                   cell=pin["cell"], status="inherited" if pin.get("parent_of") else "floor")


def paired_cells(groups, fits, depths):
    cells, towns, bands = {}, {}, {}
    for g in groups:
        name, town = g["region"], g["town"]
        stats = towns.setdefault(town, dict(count=0, v1=Counter(), v2=Counter()))
        for code in g["codes"]:
            if code in cells:
                raise ValueError("duplicate opportunity cell")
            cm = [depths[s].get(code) for s in SOURCES]
            labels = [compare(s, fits[s][name], x) if name else dict(v1=None, v2=None)
                      for s, x in zip(SOURCES, cm)]
            stats["count"] += 1
            row = [town, name, *cm]
            for version in ("v1", "v2"):
                old, new = (v[version] for v in labels)
                if (old or (grid.MISSING if name else "n/a")) != g[version]:
                    raise ValueError(f"changed published {version} at {code}: {old} vs {g[version]}")
                change = flip(old, new)
                stats[version][change] += 1
                row.extend((old, new, change))
            cells[code] = row
            if town in ("留寿都村", "赤井川村", "共和町", "仁木町", "倶知安町") and any(
                    v["v1"] == "marginal" for v in labels) and None not in cm:
                bands[code] = [(x-fits[s][name]["mesh_cm_star"])/fits[s][name]["mesh_se_cm"]
                               for s, x in zip(SOURCES, cm)]
    order = PRIORITY + sorted(towns.keys() - set(PRIORITY))
    return dict(cells=cells, towns={t: towns[t] for t in order if t in towns}, band_se=bands,
                columns="town region cm12 cm22 v1_12 v1_22 flip1 v2_12 v2_22 flip2".split())


def build(check=False):
    fits = fit_sources()
    if fits["G02-22"] != inputs.cached_payload(LINE)["regions_g02_22"]:
        raise ValueError("refit G02-22")
    groups = inputs.cached_payload(inputs.GRID)["cells"]
    codes = {c for g in groups for c in g["codes"]}
    rows = list(samples())
    cards = {pid: p for pid, p in inputs.cached_payload(LINE)["plots"].items()
             if p.get("mesh_code") and p.get("basis") == "mesh" and p.get("mesh_src") == snow.MESH_SRC}
    all_codes = codes | {r["cell"] for r in rows} | {p["mesh_code"] for p in cards.values()}
    depths = {s: grid.depths(all_codes, True, source=s) for s in SOURCES}
    report = paired_cells(groups, fits, depths)
    report["cards"] = {}
    for pid, p in cards.items():
        record = dict(cell=p["mesh_code"], region=p["region"])
        for source in SOURCES:
            cm = depths[source].get(p["mesh_code"])
            record[source] = dict(cm=cm, **compare(source, fits[source][p["region"]], cm))
        old = record[snow.MESH_SRC]
        if (old["cm"], old["v1"], old["v2"]) != (p["plot_mesh_cm"], p["verdict"], p["verdict_v2"]):
            raise ValueError("changed card " + pid)
        for version in ("v1", "v2"):
            record[version] = flip(*(record[s][version] for s in SOURCES))
        report["cards"][pid] = record
    report["preview_source"] = inputs.policy()["mesh_src"]
    report["coverage"] = {s: dict(present=len(codes & d.keys()), missing=sorted(codes-d.keys()))
                          for s, d in depths.items()}
    report["regions"] = {}
    for name in sorted(snow.MESH_REGIONS):
        pair = {s: {k: v for k, v in fits[s][name].items() if k != "stations"} for s in SOURCES}
        pair["delta_cm"] = {v: snow.floor_fields(pair["G02-22"])[v][1]-snow.floor_fields(pair["G02-12"])[v][1]
                            for v in ("v1", "v2")}
        report["regions"][name] = pair
    report["sites"], report["misses"] = [], []
    for r in rows:
        for s in SOURCES:
            fit = fits[s][r["region"]]
            cm = depths[s].get(r["cell"])
            _, threshold, se = snow.floor_fields(fit)[r["version"]]
            r[s] = dict(cm=cm, threshold=threshold, se=se, verdict=compare(s, fit, cm)[r["version"]])
        old, new = (r[s]["verdict"] for s in SOURCES)
        r["flip"] = flip(old, new)
        if "recorded" in r:
            if old != r.pop("recorded"):
                raise ValueError("changed baseline " + r["id"])
            report["sites"].append(r)
        else:
            if old == "pass":
                raise ValueError("not a floor stop " + r["id"])
            report["misses"].append(r)
    report["sites"].sort(key=lambda r:r["id"])
    if check and report != inputs.cached_payload(inputs.FLOOR_CURRENCY):
        raise ValueError("snow comparison differs from pinned inputs")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = build(args.check)
    if not args.check:
        path = inputs.ROOT / inputs.FLOOR_CURRENCY
        path.write_text(json.dumps(inputs.stamped(inputs.FLOOR_CURRENCY, result), ensure_ascii=False,
                                   separators=(",", ":"), allow_nan=False)+"\n")
    print(len(result["cells"]), "cells", len(result["sites"]), "sites", len(result["misses"]), "floor records")
