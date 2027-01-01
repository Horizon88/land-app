"""Offline, municipality-by-municipality inventory. Never publish local paths."""

from snowrecon_r159 import *


def archive_pins():
    os.environ.setdefault("SNOWRECON_SCRATCH", str(T))
    from snowrecon_r155_archives import walk

    catalog = collections.defaultdict(set)
    for name, v in read(inp.R155)["archives"]["inventory"].items():
        for x in v["pins"]:
            catalog[name].add((x["size"], x["sha256"]))
    for f in ("scripts/snowrecon_moj2026.json", inp.B71_R7_ARCHIVES):
        for name, size, h in walk(read(f)):
            if size and h:
                catalog[name].add((size, h))
    for x in other("10_census")["towns"].values():
        if x["file"]:
            catalog[x["file"]].add((x["bytes"], x["sha256"]))
    return catalog


def inventory():
    files, errors = read(T / "inventory")
    catalog = archive_pins()
    archives = {}
    for name in sorted(set(files) | set(catalog)):
        copies = collections.Counter(
            (x["size"], x["sha256"]) for x in files.get(name, [])
        )
        archives[name] = [
            dict(size=size, sha256=h, copies=n, matched=(size, h) in catalog[name])
            for (size, h), n in copies.items()
        ]
    return archives, errors


def ledger(archives):
    towns = {}

    def row(k, name=None):
        x = towns.setdefault(k, dict(name=None, methods={}, archives=[]))
        if name and not x["name"]:
            x["name"] = name
        return x

    for name, copies in archives.items():
        row(name[:5])["archives"].append(name)

    def add(code, method, v):
        x = row(code, v.get("town") or v.get("name"))
        x["methods"][method] = {
            k: v[k]
            for k in (
                "status",
                "strict",
                "wide",
                "km2",
                "belt_ha",
                "whole",
                "outside",
                "inside",
                "eligible",
                "projections",
                "flags",
                "counts",
                "lots",
                "tiers",
                "missing",
                "contacts",
            )
            if k in v
        }

    for product, method in [
        (inp.R145_CENSUS, "R145–148 strict/wide"),
        (inp.HOK_B71_CENSUS, "B71 1–3 belt"),
        (inp.HOK_B71_R4_CENSUS, "B71 4–5 blocks"),
        (inp.R151_CENSUS, "R151 outer band"),
        (inp.R153_CENSUS, "R153 northern belt"),
        (inp.R154_CENSUS, "R154 belt extension"),
    ]:
        d = read(product)
        for k, v in d["towns"].items():
            add(k, method, v)
        for v in d.get("lots", {}).values():
            rec = row(v["code"])["methods"].setdefault(method, {})
            if "area" in v:
                rec["wholeLotM2"] = rec.get("wholeLotM2", 0) + v["area"]
            else:
                rec["areaMissing"] = rec.get("areaMissing", 0) + 1
            rec["lotRows"] = rec.get("lotRows", 0) + 1
        if product == inp.HOK_B71_R4_CENSUS:
            by = collections.defaultdict(list)
            for i, x in d["rows"].items():
                for k in x["towns"]:
                    by[k].append(i)
                    rec = row(k)["methods"][method]
                    if x.get("point"):
                        rec.setdefault("example", x["point"])
                    key = (
                        "singleTownBlockM2" if len(x["towns"]) == 1 else "sharedBlockM2"
                    )
                    rec[key] = rec.get(key, 0) + x["area"]
            for n in (152, 153, 154, 155):
                tested = read(getattr(inp, "R" + str(n)))["results"]
                for k, ids in by.items():
                    members = [i for i in ids if (i if n == 152 else "H" + i) in tested]
                    if members:
                        row(k)["methods"]["R" + str(n) + " block replay"] = dict(
                            blocks=len(members),
                            includingSharedM2=sum(
                                d["rows"][i]["area"] for i in members
                            ),
                        )
    for x in read(inp.B71_R6_CENSUS)["seeds"]:
        for k, name in x["towns"].items():
            y = row(k, name)["methods"].setdefault(
                "B71 6–9 former hills", dict(seeds=[])
            )
            y["seeds"].append(x["id"])
            y.setdefault("example", x["point"])
    for h in other("9")["rows"]:
        if h.get("code") in towns:
            m = row(h["code"])["methods"].setdefault("B71 9 native windows", {})
            m.setdefault("verdicts", collections.Counter())[h["verdict"]] += 1
            if "pixels" in h:
                m["windowPixels"] = m.get("windowPixels", 0) + h["pixels"]
    cards = read(inp.HOK_B71_R5)["cards"]
    assert all(x["town"] == "留寿都村" for x in cards)
    row("01397")["methods"]["B71 5 lines"] = dict(
        configurationM2=[x["area"] for x in cards], lines=len(cards)
    )

    def footprint(product, shapes):
        ids = sorted({i for x in shapes for i in x["lots"]})
        return dict(
            shapes=len(shapes),
            uniqueLots=len(ids),
            wholeLotM2=sum(product["parcels"][i]["area"] for i in ids),
        )

    growth = read(inp.R156)
    assert all(x["codes"] == ["01404"] for x in growth["rows"].values())
    row("01404")["methods"]["R156 growth"] = footprint(
        growth, list(growth["sets"].values())
    )
    for x in growth["anchors"]:
        row("01404" if x["block"] == "H8003" else "01205")["methods"]["R156 anchor"] = (
            dict(block=x["block"], lots=x["count"])
        )
    fine = read(inp.R157)
    for code, groups in [("01404", ("growth", "8003")), ("01205", ("1518",))]:
        row(code)["methods"]["R157 subsets"] = footprint(
            fine, [x for x in fine["rows"].values() if x["group"] in groups]
        )
    for k, v in other("10_census")["towns"].items():
        row(k, v["name"])
        if v["file"]:
            add(k, "B71 10 reserved", v)
    for k, x in towns.items():
        x["pinned"] = any(z["matched"] for f in x["archives"] for z in archives[f])
        x["sliceHa"] = None
        if not x["pinned"]:
            x["reason"] = "archive not pinned or absent locally"
        elif (
            "B71 10 reserved" in x["methods"]
            and x["methods"]["B71 10 reserved"]["whole"]
            == x["methods"]["B71 10 reserved"]["inside"]
        ):
            x.update(reason="public-coordinate lots within lane 10 scope", sliceHa=0)
        elif k.startswith("01") and "R151 outer band" in x["methods"]:
            m = x["methods"]["R151 outer band"]
            if m.get("status") in ("screened", "no passing cell") and (
                "B71 10 reserved" in x["methods"]
                or m.get("status") == "no passing cell"
                or m.get("lots", {}).get("outside") == 0
            ):
                x.update(
                    reason="R151 outer band · "
                    + m["status"]
                    + " · inner belt where applicable reserved",
                    sliceHa=0,
                )
            else:
                x["reason"] = "check archive scope"
        else:
            x["reason"] = "check archive scope"
    towns["20486"][
        "unplaced"
    ] = "小谷村 · 13 matching 任意座標 sheets lack public coordinates. No parcel placed."
    return towns


if __name__ == "__main__":
    os.environ["SNOWRECON_SCRATCH"] = str(T)
    a, e = inventory()
    towns = ledger(a)
    print(
        collections.Counter(x["reason"] for x in towns.values()),
        [k for k, x in towns.items() if x["reason"] == "check archive scope"],
    )
    write(T / "audit", dict(archives=a, scanWarnings=e, towns=towns))


def extents():
    from snowrecon_r151 import CENTRES, G, few, r

    files = read(T / "inventory")[0]
    paths = read(T / "paths")
    catalog = archive_pins()
    out = {}
    for name, v in sorted(files.items()):
        if not name.startswith("01"):
            continue
        for z in v:
            if (z["size"], z["sha256"]) not in catalog[name]:
                continue
            f = Path(paths[z["pathKey"]])
            assert sha(f.read_bytes()) == z["sha256"]
            gs = [g for g, _ in few.b.whole_lots(r.v.fringe.stream(f))]
            xy = sh.get_coordinates(sh.centroid(gs))
            dist = np.min(
                [
                    G.inv(*xy.T, np.full(len(xy), x), np.full(len(xy), y))[2]
                    for x, y in CENTRES.values()
                ],
                axis=0,
            )
            out[name[:5]] = dict(
                whole=len(gs),
                within40=int((dist <= 40000).sum()),
                beyond80=int((dist > 80000).sum()),
                maxM=float(dist.max()),
                point=list(xy[dist.argmax()]),
            )
            print(name, out[name[:5]], flush=True)
            write(T / "extents", out)
            break
