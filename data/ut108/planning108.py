"""Inspect public zoning, returning counts only. No automated recorder access."""

from summit108 import *


def run():
    web = read(W / "web")
    q = web["planning"]
    entries = get(q["url"], q=q["query"], num=100, f="json")
    print([a["title"] for a in entries["results"][12:]])
    out = {}
    for v in entries["results"]:
        if not re.search("zoning|pud|planned unit|plat", v["title"], re.I):
            continue
        url = v["url"]
        for layer in get(url, f="json").get("layers", []):
            print(layer["name"], layer["id"], flush=True)
            link = url + "/" + str(layer["id"])
            entry = out[link] = dict(date=str(date.today()), lots={})
            try:
                md = get(link, f="json")
                cols = [
                    f["name"]
                    for f in md["fields"]
                    if re.search("pud|zone|zoning|plan_type|subdiv", f["name"], re.I)
                ]
                if link.endswith("Zoning_Service/FeatureServer/3"):
                    cols = ["Label", "DESCRIPTIO", "LABEL_1"]
                entry["fields"] = cols
                print(cols, flush=True)
                if not cols:
                    continue
                for i, h in read(W / "triple").items():
                    p = transform(project(32612, 4326), sh.from_wkb(h))
                    result = query(
                        link,
                        **spatial(p),
                        outFields=",".join(cols),
                        returnGeometry="true"
                    )
                    hits = [
                        f["attributes"]
                        for f in result["features"]
                        if f.get("geometry")
                        and sh.make_valid(geometry(f["geometry"])).intersection(p).area
                        > 0
                    ]
                    entry["lots"][i] = dict(
                        hits=len(hits),
                        pud_signal=any(
                            re.search(
                                r"\bPUD\b|planned unit", str(list(r.values())), re.I
                            )
                            for r in hits
                        ),
                    )
            except Exception as e:
                entry["error"] = status(e)
    safe(out)
    write(D / "planning.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", bounded):
        run()
