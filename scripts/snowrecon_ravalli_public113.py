"""One-site public comparisons. Store only classes and opaque identifiers."""

from snowrecon_ravalli113 import (
    D,
    R,
    W,
    read,
    save,
    keys,
    polys,
    labels,
    stage,
    clean,
    patch,
    old,
    xy,
    inv,
    sh,
    transform,
    edge,
    sys,
    r,
    base,
)
import snowrecon_mtsite111 as site
import snowrecon_ravalli_sources112 as sources
import json, re

ids = [keys[i - 1] for i in (1, 3, 4, 10)]
ref = read(D / "stop-6.json")
lots = {labels[k]: polys[k] for k in ids if labels[k] in ref["lots"]}
area = sh.union_all(list(lots.values()))


def control():
    with patch.multiple(
        site,
        D=D,
        stage=stage,
        clean=clean,
        ids=ids,
        save=lambda path, v: save(
            path,
            dict(v, lots={labels[k]: w for k, w in v["lots"].items()}, references=[]),
        ),
    ):
        site.resort()
    result = read(D / "control.json")
    result.pop("references")
    save(D / "control.json", result)


def land():
    with patch.multiple(
        site,
        D=D,
        stage=stage,
        clean=clean,
        ids=list(lots),
        polys=lots,
        q={k: transform(edge.ll, p) for k, p in lots.items()},
    ):
        site.land()


def roads():
    with patch.multiple(
        site, D=D, stage=stage, clean=clean, site=dict(best=ref["longest"])
    ):
        site.roads()
    gap = sh.LineString(
        [ref["longest"]["bottom"], read(D / "roads.json")["segments"][0]["line"][0]]
    )
    print(transform(xy, gap).length)
    save(D / "site.json", dict(connector=list(gap.coords)))


def rights():
    with patch.multiple(sources, D=D, prior=D, stage=stage, clean=clean):
        sources.roads()


def search():
    stage("search")
    for q in [
        '"Montana" AND "Managed Areas" type:"Feature Service"',
        '"Ravalli" AND "subdivision" type:"Feature Service"',
        '"ski" AND "permit boundary" AND "montana" type:"Feature Service"',
    ]:
        print(old.search(q)[:4])
    clean("search")


def primary():
    chosen = {
        labels[k]: polys[k] for k in ids if labels[k] in read(D / "stop-8.json")["lots"]
    }
    sub = D / "primary"
    sub.mkdir(exist_ok=True)
    with patch.multiple(
        site,
        D=sub,
        stage=lambda _: stage("primary"),
        clean=lambda _: clean("primary"),
        ids=list(chosen),
        polys=chosen,
        q={k: transform(edge.ll, p) for k, p in chosen.items()},
    ):
        site.land()


def investigate():
    stage("terms")
    for query in [
        '"Montana" "Managed Areas"',
        '"Montana" "Managed Lands"',
        '"Montana" "Conservation Easements"',
    ]:
        print(
            [
                v
                for v in old.search(query)
                if re.search("Montana|Managed Areas", v[0], re.I)
            ][:5]
        )
    for name, url in [
        ("MTNHP", "https://mtnhp.org/"),
        ("MSDI", "https://msl.mt.gov/geoinfo/msdi/cadastral/"),
        ("Planning", "https://ravalli.us/127/Planning"),
        (
            "FWP",
            "https://fwp.mt.gov/conservation/habitat/landowner-programs/conservation-easements",
        ),
    ]:
        raw = old.get(name, url)
        if raw:
            doc = old.BeautifulSoup(raw, "html.parser")
            print(
                name,
                doc.title.get_text()[:80] if doc.title else None,
                [
                    a["href"]
                    for a in doc.select("a[href]")
                    if re.search(
                        "managed|conservation|subdiv|planning", a["href"], re.I
                    )
                ][:5],
            )
    clean("terms")


def plats():
    stage("plats")
    shared = sh.union_all([polys[i] for i in ids] + [old.p])
    bounds = transform(edge.ll, shared.buffer(10)).bounds
    out = {}
    for name, url in [
        ("Subdivision_Plats", old.county + "Subdivision_Plats/FeatureServer/0"),
        (
            "Amended_Subdivision_Plats",
            old.county + "Amended_Subdivision_Plats/FeatureServer/0",
        ),
        ("county easements", old.county + "Conservation_Easements/FeatureServer/0"),
        ("MSDI", r.c.maps()["state"][0]),
        ("NCED", r.ce_source()[0]),
    ]:
        hits = r.spatial(name, url, "*", bounds)
        if hits is None:
            out[name] = dict(url=url, status="unavailable")
            continue
        union = sh.union_all([transform(edge.xy, g) for g, _ in hits])
        out[name] = dict(
            url=url,
            count=len(hits),
            area_m2={labels[i]: union.intersection(polys[i]).area for i in ids},
            original_m2=union.intersection(old.p).area,
        )
        print(name, out[name])
    save(D / "plats.json", out)
    clean("plats")


def categories():
    stage("types")
    data = read(D / "managed.json")
    bounds = transform(
        edge.ll, sh.union_all([polys[i] for i in ids] + [old.p]).buffer(10)
    ).bounds
    hits = r.spatial(
        "Management types", data["url"], "MA_TYPE,UNITTYPE,INSTTYPE,Des_Tp", bounds
    )
    for g, a in hits:
        print(a)
    for q in [
        '"Ski Areas" AND "Special Use" AND "Forest Service"',
        '"Bitterroot" AND "ski" AND "permit"',
    ]:
        print(
            [(n, u) for n, u in old.search(q) if re.search("permit|ski area", n, re.I)][
                :4
            ]
        )
    clean("types")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
