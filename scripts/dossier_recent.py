"""Public navigation for the newer, standalone survey formats."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs"
US = DOC / "snowrecon_us"
OUT = DOC / "dossiers"


def read(path):
    return json.loads(path.read_bytes())


def record(key, label, geometry, **extra):
    return dict(id=str(key), label=label, geometry=geometry, **extra)


def point(xy):
    return dict(type="Point", coordinates=xy)


def fit(row):
    return point([row["fit"]["lon"], row["fit"]["lat"]])


def lift(row):
    return dict(type="LineString", coordinates=row["lift"]["line"])


def frontier(data):
    # The reported snow sample is a survey point, not a parcel boundary.
    for x in data["frontier"]:
        yield record(x["shape"], f"{x['k']} · {x['shape'][:8]} · Survey",
                     point(x["snow"]["point"]))


def japan():
    for number, field, location in [
        (165, "cards", "base"), (166, "roads", "point"),
        (167, "frontier", "point"), (168, "rows", "labelPoint"),
    ]:
        name = f"r{number}"
        rows = read(DOC / f"snowrecon_{name}.json")[field]
        yield name, [
            record(x["id"], f"R{number} · {i}", point(x[location]), plot=x["id"])
            for i, x in enumerate(rows, 1)
        ]

    # Preserve the survey's geographic lines. Never substitute a town centre.
    d = read(DOC / "snowrecon_b71_r16.json")
    rows = [record(k, " + ".join(map(str, x["retained"])), lift(x))
            for k, x in d["survey"].items()]
    rows.append(record(d["five"]["id"], " + ".join(map(str, d["five"]["group"])), lift(d["five"])))
    for group in [d["rings"]["rows"], d["pending"]]:
        for key, x in group.items():
            bases = [r["base"] for r in x["roads"]]
            rows.append(record(key, x["k"] + " · " + " + ".join(map(str, x["group"])),
                               dict(type="GeometryCollection", geometries=[point(b) for b in bases])))
    for x in d["zone"]["roots"]:
        group = "+".join(map(str, x["group"]))
        rows.append(record("root-" + group, "06322 · " + group,
                           lift(d["zone"]["baseline"][x["shape"]])))
    for x in d["zone"]["examples"].values():
        group = "+".join(map(str, x["group"]))
        rows.append(record("example-" + group, "06322 · " + group, point(x["point"])))
    yield "b71_r16", [*rows, *frontier(d)]
    older = d["rings"]["rows"]
    d = read(DOC / "snowrecon_b71_r17.json")
    measured = {k: x for k, x in d["measured"].items() if "roads" in x}
    ordered = {d["ranked"][0]: d["rows"][d["ranked"][0]], **d["rows"], **d["extra"], **measured}
    rows = [record(k, x["k"] + " · " + k[:8] + " · " + " + ".join(map(str, x["group"])), lift(x))
            for k, x in ordered.items()]
    for k in sorted(d["six"].keys() - ordered.keys()):
        x = older[k]
        rows.append(record(k, x["k"] + " · " + k[:8], point(x["roads"][0]["base"])))
    rows.append(record(d["five"]["id"], " + ".join(map(str, d["five"]["group"])), lift(d["five"])))
    yield "b71_r17", [*rows, *frontier(d)]
    d = read(DOC / "snowrecon_b71_r18.json")
    rows = [record("primary", "02321 · 42 + 43 + 1-5", lift(d["site"]["primary"]))]
    for group in d["groups"].values():
        for k, x in group["results"].items():
            rows.append(record(k, x["k"] + " · " + " + ".join(map(str, x["group"])), lift(x)))
    yield "b71_r18", [*rows, *frontier(d)]


def usa():
    from pyproj import Transformer

    # Utah reports use UTM zone 12N. Show only the published access connector.
    transform = Transformer.from_crs(32612, 4326, always_xy=True).transform
    for number in (113, 114, 115):
        rows = []
        for x in read(ROOT / f"data/ut{number}/cards.json"):
            key = x["key"] if number != 115 else "+".join(x["lots"])
            route = x["stop" if number == 115 else "longest"]["connector"]
            rows.append(record(key, key.replace("+", " + "), dict(
                type="LineString", coordinates=[transform(*p) for p in route])))
        yield f"us-ut{number}", rows

    ranks = {r["id"]: r["geometry"] for r in read(OUT / "us-mtqueue111.json")}
    queue = read(US / "queue113/queue.json")
    for x in queue:
        if (x.get("fit") or {}).get("lat") is not None:
            ranks[f"rank-{x['rank']}"] = fit(x)
    def ranked(x, prefix):
        rank = str(x["rank"])
        return record(prefix + rank, "MT " + rank + " · " + " + ".join(x["lots"]), ranks["rank-" + rank])

    yield "us-queue113", [ranked(x, "rank-") for x in queue]
    # The two Oregon retries use the same one-based Warners inventory ranks.
    layouts = list(read(ROOT / "data/snowrecon_us_warners96/layouts.json").values())
    def oregon(name, prefix):
        for row in read(US / name / "oregon.json"):
            rank = row["rank"]
            x = layouts[rank - 1]
            assert x["getting_there_km"] == row["travel"]
            yield record(prefix + str(rank), f"OR {rank}", fit(x))

    rows = [record(x["fit"]["status"] + "-" + "-".join(x["lots"]),
                   "MT " + str(x["rank"]) + " · " + " + ".join(x["lots"]), fit(x))
            for x in read(US / "residual114/layouts.json")]
    rows.append(record("review-4", "MT 4", ranks["rank-4"]))
    rows.extend(ranked(x, "resolution-") for x in read(US / "residual114/resolution.json"))
    yield "us-residual114", [*rows, *oregon("residual114", "oregon-")]
    rows = [record("wy-" + x["lots"], "WY · " + x["lots"], fit(x))
            for x in read(US / "carbon116/carbon.json")["replays"]]
    yield "us-carbon116", [*rows, *oregon("carbon116", "or-")]
    yield "us-provenance115", [
        record(str(i), f"Record {i}", fit(x))
        for i, x in enumerate(read(US / "provenance115/ledger.json"), 1)]
    root = US / "report-ready/ravalli"
    variants = read(root / "alternative/variants.json")
    originals = [read(root / "stop-100.json"), variants["plus70"],
                 variants["plus56"], read(root / "stop-105.json")]
    rows = [record(str(i), " + ".join(x["lots"]), fit(x))
            for i, x in enumerate(originals, 1)]
    choices = read(root / "alternative/choices.json")
    for key, x in read(root / "alternative/evaluation.json").items():
        choice = choices[int(key)]
        assert choice["lots"] == x["lots"]
        rows.append(record("stop-" + key, " + ".join(x["lots"]), fit(choice)))
    yield "us-ravalli-113", rows


def register(reports):
    for name, rows in [*japan(), *usa()]:
        assert len({r["id"] for r in rows}) == len(rows), name
        reports[name] = name
        (OUT / f"{name}.json").write_text(json.dumps(rows, separators=(",", ":")) + "\n")
