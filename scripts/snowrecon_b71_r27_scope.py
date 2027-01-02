"""Stage 0 only. Reverify the protected inventory and import frozen counts."""

from snowrecon_b71_r26_scope import build, doc, manifest, Path, os, json
import gzip

D = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane27"
P = Path("scripts/snowrecon_b71_r27_scope.json")


def scope():
    s = build()
    assert s == doc(26)["scope"]
    c = json.load(gzip.open("docs/snowrecon_b71_r26_census.json.gz"))["towns"]
    towns = {k: dict(rows=t["inherited"], baseM=s["former"][k]) for k, t in c.items()}
    assert len(towns) == 13 and sum(t["rows"] for t in towns.values()) == 1447872
    return dict(
        base="9e1e5399a8bd80072f099a10684fe08edcddb276",
        floor=s["floor"],
        pins=s["pins"],
        towns=towns,
        tohoku=[x for x in s["archives"] if x["name"][:2] in ["04", "06", "07"]],
        north=[x for x in s["archives"] if x["north"]],
    )


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    f = D / "before"
    if not f.exists():
        f.write_text(json.dumps(manifest()))
    assert json.loads(f.read_bytes()) == manifest()
    s = scope()
    P.write_text(json.dumps(s, indent=2) + "\n")
    print(s["towns"], [x["name"] for x in s["tohoku"] if x["status"] != "absent"])
