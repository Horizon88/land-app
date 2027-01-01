"""Reacquire whole Nevada features by APN, never by search envelope."""

from west105 import *
import west105 as west
from width108 import shared, D
from check_snowrecon_story import safe
from datetime import date


def run():
    root = Path("data/snowrecon_us_wy103")
    src = read(root / "coverage.json")["sources"]
    keys = [
        k
        for k, r in read(root / "strip.json").items()
        if r.get("reason") == "edge of source envelope"
    ]
    assert len(keys) == 11
    geo = {}
    rows = {}
    for k in keys:
        _, _, c, i = k.split("|")
        path = W / ("nv108-" + i)
        if not path.exists():
            q = api(
                src["ndwr"][0],
                where=f"County='{c}' AND APN='{i}'",
                outFields="APN",
                outSR=32611,
                returnGeometry="true",
            )
            write(
                path,
                [
                    sh.make_valid(geometry(f["geometry"])).wkb_hex
                    for f in q["features"]
                    if f.get("geometry")
                ],
            )
        ps = read(path)
        print(k, len(ps), flush=True)
        if not ps:
            rows[k] = dict(status="unresolved", reason="no county APN match")
            continue
        geo["NV|" + k] = sh.union_all([sh.from_wkb(h) for h in ps])
    with patch.object(west, "targets", lambda: geo):
        nv = nv_masks(geo)
    pad = padtrees()[0]
    for key, p in geo.items():
        k = key[3:]
        m, unknown = public("sma", p, 32611, nv)
        z = transform(project(32611, 5070), p)
        _, d = shared.permitted_footprint(
            z, dict(pad=clipped(pad, z.envelope.buffer(100)))
        )
        d.update(shared.permitted_footprint(p, dict(sma=m))[1])
        trim = [n for n, v in d.items() if not shared.a.m.permitted({n: v})]
        rows[k] = dict(
            area_m2=p.area,
            sources=d,
            uncovered_m2=unknown,
            trim=trim,
            status=(
                "resolved (survey only)"
                if trim
                else "unresolved" if unknown else "resolved (retained)"
            ),
            reason=(
                "over 5 m"
                if trim
                else "incomplete SMA" if unknown else "within tolerance"
            ),
        )
        print(k, rows[k]["status"], flush=True)
    out = dict(
        date=str(date.today()), ndwr=src["ndwr"][0], sma=SERVICES["sma"][0], rows=rows
    )
    safe(out)
    write(D / "nv.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
