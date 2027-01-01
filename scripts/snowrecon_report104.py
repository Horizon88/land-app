"""Citations and release data. Keep prior exclusions visible and last."""

from snowrecon_remainder104 import (
    Counter,
    D,
    OLD,
    US,
    W,
    c,
    d,
    defaultdict,
    edge,
    field,
    json,
    r,
    re,
    read,
    save,
    sh,
    stage,
    subprocess,
    sys,
    transform,
)
from snowrecon_close104 import EX
from snowrecon_batch104 import historical


def citations():
    base = read(OLD / "citations.json")["lots"]
    mt = defaultdict(set, {i: set(v) for i, v in base.items()})
    for i, refs in c.prior().items():
        mt[i].update(refs)
    for i in read(OLD / "boundary.json"):
        mt[i].add("edge102/boundary.json")
    data = US.parents[1] / "data"
    old = read(data / "snowrecon_us_gate74_cascades/previous.json")
    controls = [dict(**x, source="site91/field.json") for x in field.controls()[:2]]
    for k, x in old["exclusions"].items():
        controls.append(
            dict(
                lots=list(x["lots"]),
                rank=x["rank"],
                land=x["land"],
                source="gate74_cascades/previous.json",
            )
        )
    controls.append(
        dict(lots=["401E000000200"], land=EX, source="absaroka93 · Jackson")
    )
    review = json.loads(
        subprocess.check_output(["git", "show", "d4cacca7:data/id102/review.json"])
    )
    clear = {
        i: v["parcel"]
        for x in review["cards"]
        if x["county"] == "Clearwater"
        for i, v in x["lots"].items()
        if v["operating"]["tuple_hit"]
    }
    assert len(clear) == 26
    controls.append(
        dict(
            lots=sorted(clear.values()),
            features=sorted(clear),
            land=EX,
            source="#669 · Clearwater · d4cacca7",
        )
    )
    refs = read(data / "snowrecon_us_absaroka93/citations.json")
    west = defaultdict(set)
    for file, items in refs.items():
        for x in items:
            if x.get("parcel"):
                west[str(x["parcel"])].add(file)
    for stem in ("absaroka93", "warners96"):
        for x in read(data / f"snowrecon_us_{stem}/layouts.json").values():
            for i in x["lots"]:
                west[str(i)].add(stem + "/layouts.json")
    for v in read(data / "snowrecon_us_absaroka93/parcels.json").values():
        for z in v["info"].values():
            if z.get("lot"):
                west[z["lot"]].add("absaroka93/parcels.json")
    for k, x in read(US / "private91/sites.json").items():
        if "Cascades" in x["region"]:
            for i in x["lots"]:
                west[i].add("private91/sites.json")
    for stem in ["gaps88/wa", "retry90/sites"]:
        for i, x in read(US / (stem + ".json")).items():
            west[i].add(stem + ".json")
            for key in ("contacts", "state_only"):
                for lot, ns in (x.get(key) or {}).items():
                    west[lot].add(stem + ".json")
                    for z in ns:
                        west[z["lot"]].add(stem + ".json")
    for x in read(US / "retry90/tnm.json").values():
        for k in x["missing"]:
            for i in k.split("+"):
                west[i].add("retry90/tnm.json")
    for k in read(US / "recovery93/pierce.json"):
        for i in k.split("-", 1)[-1].split("+"):
            west[i].add("recovery93/pierce.json")
    for i in ["1710000000101", "1710000000103"]:
        west[i].add("gate74_cascades/previous.json")
    king = json.loads(
        subprocess.check_output(
            ["git", "show", "73f13e5d3:docs/snowrecon_us/king101/king.json"]
        )
    )
    for layout in king["rows"]:
        for i in layout.split("+"):
            west[i].add("king101/king.json · contact_only")
    for k in list(west):
        if k and "+" in k:
            for i in k.split("+"):
                west[i].update(west[k])
            del west[k]
    prior = dict(
        OR={
            k: x["status"]
            for k, x in read(data / "snowrecon_us_warners96/layouts.json").items()
        },
        WA={k: king[k] for k in ["Lewis", "Pierce"]},
        King=len(king["rows"]),
        WA_DNR="403 · no retry",
        Klickitat="rank66 · cited",
    )
    save(
        D / "citations.json",
        dict(
            closure=prior,
            mt={
                k: sorted(v)
                for k, v in sorted(mt.items())
                if re.fullmatch("[0-9A-Z]{17}", k)
            },
            closed=historical(),
            west={
                k: sorted(v)
                for k, v in sorted(west.items(), key=lambda t: str(t[0]))
                if k
            },
            controls=controls,
        ),
    )


def report():
    folder = stage("combined")
    rows = read(folder / "layouts")
    results = read(folder / "measured") if (folder / "measured").exists() else {}
    rows.update(results)
    refs = read(D / "citations.json")["mt"]
    for k, x in rows.items():
        assert x["reason"] != "queued"
        x["prior"] = sorted({v for i in x["lots"] for v in refs.get(i, [])})
        if "measurement" in x:
            m = x["measurement"]
            x["short_m"] = 150 - m["return_m"]
            x["shape_note"] = (
                f"Return {m['return_m']} m versus Sweet Grass 482.558837890625 m. Height above floor {m['vertical_m']} m. Base to road {m['base_road_m']} m."
            )
    save(
        D / "layouts.json",
        dict(sorted(rows.items(), key=lambda kv: kv[1]["land"] == EX)),
    )
    print(len(rows), Counter(x["reason"] for x in rows.values()), flush=True)
    print(
        [
            (k, x["reason"], x.get("measurement", {}).get("return_m"))
            for k, x in results.items()
        ],
        flush=True,
    )
    out = {}
    for k, x in results.items():
        polys = {}
        for i in x["lots"]:
            polys[i] = sh.geometry.shape(read(folder / "geo")[i]["geometry"])
        p = sh.union_all(list(polys.values()))
        cases = {}
        for key, url in [("historic", r.st.HIST), ("acquisitions", r.st.MLRS)]:
            hits = r.spatial(key, url, "PAT_NR,CSE_DISP", p.bounds)
            cases[key] = (
                [
                    dict(
                        area_m2=transform(edge.xy, g.intersection(p)).area,
                        status=z["CSE_DISP"],
                        patent=bool(z.get("PAT_NR")),
                    )
                    for g, z in hits
                    if g.intersection(p).area
                ]
                if hits is not None
                else "unresolved"
            )
        out[k] = dict(
            recorded_class=x["recorded_class"],
            cases=cases,
            easement=d.easement(polys),
            samples=r.sale(polys),
            availability="unresolved",
            winter_access="unresolved",
            deed_limits="unresolved",
            indirect_control=x["land"],
            travel_km=x["travel_km"],
            result=x["reason"],
        )
        save(D / "handoff.json", out)


def trim():
    for folder in W.glob("mt*"):
        if (folder / "layouts").exists():
            before = r.guard()
            for p in folder.iterdir():
                if p.name.startswith(("USGS_", "tl_", "state")) or p.suffix == ".trace":
                    p.unlink()
            save(
                D / (folder.name + "-terrain.json"),
                dict(before=before, after=r.guard()),
            )


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
