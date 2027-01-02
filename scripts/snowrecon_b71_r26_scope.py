"""Read-only Honshu archive inventory and fixed search order."""

from snowrecon_b71_r24_cache import manifest, cache, digest, Path, os, json

D = Path(os.environ["SNOWRECON_SCRATCH"]) / "lane26"
P = Path("scripts/snowrecon_b71_r26_scope.json")


def doc(i):
    return json.loads(Path(f"docs/snowrecon_b71_r{i}.json").read_bytes())


def inventory():
    pins = doc("22_inventory")["pins"]
    names = {x["name"]: x for x in pins}
    sizes = {x["verifiedBytes"]: x for x in pins if x.get("verifiedBytes")}
    found = set()
    for root, dirs, files in os.walk(cache):
        for name in files:
            p = Path(root) / name
            if p.is_symlink() or not p.is_file():
                continue
            a = names.get(name) or sizes.get(p.stat().st_size)
            if a and digest(p) == a["sha256"]:
                found.add(a["name"])
    return [
        dict(
            name=a["name"],
            sha256=a["sha256"],
            status="present (verified)" if a["name"] in found else "absent",
        )
        for a in pins
    ]


def build():
    f = json.load(open("data/snowrecon_snowline.json"))["regions_g02_22"]["Tohoku"]["floor_v2"]
    assert (f["threshold"], f["se"]) == (172, 10.709340522994108)
    former = {}
    holds = []
    for i in [6, 7, 8, 9]:
        d = doc(i)
        for x in d.get("cards", d.get("rows")):
            if i == 6:
                for k in x["towns"]:
                    if k[:2] in "02 03 04 05 06 07 10 15 16 20 21".split():
                        former.setdefault(k, None)
            else:
                k = x.get("code")
                z = (x.get("reference") or {}).get("z")
                if k in former and z is not None:
                    former[k] = max(z, former[k] or z)
            if "road" in str([x.get(a) for a in ("outcome", "reason", "verdict")]).lower():
                holds.append([i, x["id"]])
    assert not holds
    rows = inventory()
    for x in rows:
        k = x["name"][:5]
        x.update(former=k in former, baseM=former.get(k), north=k[:2] in ["02", "03", "05"])
    return dict(
        base="3933aef0aa1994f6c96099934472a81d35b608d6",
        floor=f,
        pins={
            p: digest(Path(p))
            for p in [
                "data/snowrecon_snowline.json",
                "scripts/snowrecon_b71_r7_snow.py",
                "scripts/snowrecon_b71_r24_snow.py",
            ]
        },
        archives=rows,
        former=former,
        roadOnly=holds,
        bounds=[x["shape"] for x in doc(25)["frontier"] if not x["road"]["exact"]],
    )


if __name__ == "__main__":
    D.mkdir(exist_ok=True)
    p = D / "before"
    m = manifest()
    if p.exists():
        assert json.loads(p.read_bytes()) == m
    else:
        p.write_text(json.dumps(m))
    result = build()
    print(
        [(a["name"][:5], a["former"], a["north"]) for a in result["archives"] if a["status"] != "absent"]
    )
    P.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
