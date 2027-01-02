"""Nearby named peaks are context, never a claim that a lot includes the summit."""

import osmium, json, os, hashlib, math
from pathlib import Path

root = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane20"
sites = json.load(open("docs/snowrecon_b71_r19.json"))["packet"]
sites["review"] = {"drawings": list(json.loads((root / "proofs").read_bytes())["results"].values())}
out = {}
for f, keys in [
    (Path.home() / ".cache/snowrecon/hok-b71-r10/tohoku.osm.pbf", ["02321", "06322"]),
    (Path(os.environ["SNOWRECON_CHUBU"]), ["15225", "review"]),
]:
    pin = hashlib.sha256(f.read_bytes()).hexdigest()
    assert pin in Path("docs/snowrecon_b71_r18.json").read_text()
    nearby = {k: [] for k in keys}
    for n in (
        osmium.FileProcessor(f)
        .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
        .with_filter(osmium.filter.TagFilter(("natural", "peak")))
    ):
        if not n.tags.get("name"):
            continue
        for k in keys:
            a, b = sites[k]["drawings"][0]["lift"]["line"][-1]
            x, y = n.location.lon, n.location.lat
            dist = 12742000 * math.asin(
                math.sqrt(
                    math.sin(math.radians(y - b) / 2) ** 2
                    + math.cos(math.radians(b))
                    * math.cos(math.radians(y))
                    * math.sin(math.radians(x - a) / 2) ** 2
                )
            )
            if dist < 15000:
                nearby[k].append(
                    dict(
                        m=dist,
                        name=n.tags["name"],
                        node=n.id,
                        point=[x, y],
                        wiki=n.tags.get("wikipedia"),
                    )
                )
    for k in keys:
        out[k] = dict(pin=pin, near=sorted(nearby[k], key=lambda t: t["m"])[:12])
        print(k, [(t["name"], round(t["m"]), t["wiki"]) for t in out[k]["near"]], flush=True)
(root / "peaks").write_text(json.dumps(out, ensure_ascii=False))
