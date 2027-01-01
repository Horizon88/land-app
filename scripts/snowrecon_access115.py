"""Public coverage and access evidence for the actual endpoint route only."""

from snowrecon_o19_115 import (
    D,
    P,
    r,
    base,
    stage,
    clean,
    lines,
    xy,
    sh,
    transform,
    save,
    read,
    retry,
    datetime,
    timezone,
    substring,
    json,
    sys,
)
from snowrecon_access_rights import MAPS
from bs4 import BeautifulSoup
from urllib.parse import urljoin


def now():
    return datetime.now(timezone.utc).isoformat()


def layer(k, url, cols, bounds, where="1=1"):
    times = []
    for _ in range(2):
        times.append(now())
        hits = r.spatial(k, url, cols, bounds, where)
        row = r.log["requests"][-1]
        if row.get("http") != 504 and row.get("error") not in (
            "SSLError",
            "Timeout",
            "ConnectTimeout",
            "ReadTimeout",
        ):
            break
    return hits, dict(
        times=times,
        url=url,
        available=hits is not None,
        http=row.get("http"),
        error=row.get("error"),
    )


def check():
    stage("roads")
    route = lines()
    bounds = sh.union_all(route).buffer(0.0003).bounds
    report = {}
    for k, (url, cols) in {
        "public": (base.a.b.STATE, "OBJECTID"),
        "USFS": MAPS["usfs"],
        "MVUM": MAPS["mvum"],
        "MLRS": MAPS["row"],
        "USFS grants": (
            "https://services.arcgis.com/ZzrwjTRez6FJiOq4/arcgis/rest/services/Easement_Polygons_USFS/FeatureServer/0",
            "OBJECTID",
        ),
    }.items():
        hits, info = layer(k, url, cols, bounds)
        cover = sh.union_all([transform(xy, g) for g, _ in hits or []])
        info["segment_m"] = (
            [transform(xy, line).intersection(cover).length for line in route]
            if hits is not None
            else None
        )
        report[k] = info
        print(k, info)
        if k == "public" and hits is not None:
            walk = read(D / "walk.json")
            for seg, line in zip(walk, route):
                for part in seg["parts"]:
                    length = (
                        substring(transform(xy, line), part["start_m"], part["end_m"])
                        .intersection(cover)
                        .length
                    )
                    part["public_map_m"] = length
                    if (
                        length > 0
                        and abs(length - part["length_m"]) < 1e-6
                        and part["status"] != "same_block"
                    ):
                        part["recorded_comparison"] = part["status"]
                        part["status"] = "public"
            save(D / "walk.json", walk)
        save(D / "layers.json", report)
    clean("roads")


def pages():
    stage("static")
    out = []
    for key, url in [
        ("Bitterroot MVUM", "https://www.fs.usda.gov/r01/bitterroot/maps-guides"),
        ("Lolo MVUM", "https://www.fs.usda.gov/r01/lolo/maps-guides"),
        (
            "Stevensville listings",
            "https://www.bitterrootvalleyrealestate.com/stevensville-mt/",
        ),
        (
            "Florence listings",
            "https://www.bitterrootvalleyrealestate.com/florence-mt/",
        ),
        (
            "Ravalli listings",
            "https://www.realtor.com/realestateandhomes-search/Ravalli-County_MT/type-land",
        ),
    ]:
        item = dict(source=key, url=url, at=now())
        raw = retry(base.meter.fetch, key, url)
        item.update(http=r.log["requests"][-1]["http"], available=bool(raw))
        if raw:
            doc = BeautifulSoup(raw, "html.parser")
            if "MVUM" in key:
                print(
                    [
                        urljoin(url, a["href"])
                        for a in doc.select("a[href]")
                        if "mvum" in str(a).lower() or "motor vehicle" in str(a).lower()
                    ][:12]
                )
            else:
                from snowrecon_block115 import mapping

                item["matches"] = [
                    name for name, k in mapping().items() if k.encode() in raw
                ]
                item["price_markers"] = doc.get_text().count("$")
        print(item)
        out.append(item)
    save(D / "pages.json", out)
    clean("static")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
