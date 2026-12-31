from checks import *
from records import retrieve


def cache():
    keys = set()
    for f in W.glob("UT-*.check"):
        keys.update(read(f).get("blocks", {}))
    with patch.object(dd, "public", lambda url, **kw: retrieve(url, **kw).content):
        ids = dd.identities("Cache", keys)
    names = us72.operating()
    rows = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    out = {}
    for i, v in ids.items():
        label = us72.n.ob.normalize(v)
        out[i] = dict(
            affiliation_signal=label in names
            or bool(
                re.search(
                    "POWDER MOUNTAIN|POWDER MTN|SKI RESORT|SKI CLUB|SNOWBASIN|SKI AREA|BEAVER MOUNTAIN|CHERRY PEAK|VAIL RESORT|ALTERRA MOUNTAIN",
                    v,
                )
            ),
            irs=sorted(
                {
                    us72.category(r, names)
                    for r in rows
                    if us72.n.ob.normalize(r["NAME"]) == label
                }
            ),
        )
    write(W / "cache", out)
    print(len(out), sum(r["affiliation_signal"] for r in out.values()))


if __name__ == "__main__":
    cache()
