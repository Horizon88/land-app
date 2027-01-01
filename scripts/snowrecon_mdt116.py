"""Consult the state's published route system and county road inventory metadata."""

from snowrecon_onward116 import *


def discover():
    stage("mdt")
    items = {}
    sources = read(P / "approach/rights.json")
    for k, v in sources.items():
        if not k.startswith("MDT") and k not in ("inventory", "maintained"):
            continue
        url = v["url"]
        raw = retry(base.meter.fetch, k, url, dict(f="json"))
        obj = json.loads(raw or b"{}")
        print(
            k,
            obj.get("name"),
            [(x["name"], x["alias"]) for x in obj.get("fields", [])][:34],
        )
        print(BeautifulSoup(obj.get("description", ""), "html.parser").get_text()[:260])
        items[k] = dict(url=url, time=now(), layer=obj.get("name"))
    save(D / "mdt.json", items)
    clean("mdt")


def logs():
    stage("routeLog")
    out = {}
    for k, v in read(D / "mdt.json").items():
        if not k.startswith("MDT"):
            continue
        fields = "SYSTEM,FUNC_CLASS,ROUTE_CATG,STATE_MNT,STATE_RESP,SEASONAL"
        hits, info = layer(
            k, v["url"], fields, sh.union_all(lines()).buffer(0.0004).bounds
        )
        records = []
        for line in lines():
            g = transform(xy, line)
            rows = []
            for geom, a in hits or []:
                projected = transform(xy, geom)
                overlap = g.intersection(projected.buffer(15)).length
                if overlap:
                    rows.append(
                        dict(
                            attributes=a,
                            near_m=overlap,
                            exact_m=g.intersection(projected).length,
                            max_offset_m=max(
                                projected.distance(
                                    g.interpolate(j / 20, normalized=True)
                                )
                                for j in range(21)
                            ),
                        )
                    )
            records.append(rows)
        info["segments"] = records
        print(k, records[-1], flush=True)
        out[k] = info
    save(D / "route-log.json", out)
    clean("routeLog")


if __name__ == "__main__":
    for op in sys.argv[1:]:
        globals()[op]()
