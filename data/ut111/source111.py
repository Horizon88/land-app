"""Fetch only public observations. Never serialize responses, keys or lookup parameters."""

from source102 import W, guard102, edges, patch, read, write, Path, sh
import summit97 as s, alternate94 as a, aff81
from datetime import date
from population110 import CACHE, SUMMIT
from shapely.ops import transform
import csv, io, json, re
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor

D = Path("data/ut111")
edges.W = W
C = s.us72.COUNTY[:-6]
U = s.COUNTY
IRS = "https://www.irs.gov/pub/irs-soi/eo_ut.csv"


def query(url, cols, where, geo=False, **kw):
    data = edges.get(
        url + "/query",
        params=dict(
            f="json", where=where, outFields=cols, returnGeometry=str(geo).lower(), **kw
        ),
    ).json()
    if "features" not in data or data.get("exceededTransferLimit"):
        raise ValueError("incomplete")
    return data["features"]


def literal(x):
    return "'" + x.replace("'", "''") + "'"


def one(url, col, key, cols):
    rows = query(url, cols, col + "=" + literal(key))
    return rows[0]["attributes"] if len(rows) == 1 else None


def identity(county, i):
    if county == "Summit":
        v = one(U, "SERIAL", i, s.fields)
        return s.person(v) if v else ("", "")
    if county == "Cache":
        v = one(C, "tax_id", i, aff81.fields) or one(
            C, "tax_id", i.replace("-", ""), aff81.fields
        )
        return aff81.identity(v) if v and v["owner_name"] else ("", "")


def targets(k):
    c, ids = k.split("|")[1:]
    ts = [identity(c, i) for i in ids.split("+")]
    assert len(set(ts)) == 1 and all(ts[0])
    return ts[0]


def error(e):
    return (
        str(e.response.status_code)
        if getattr(e, "response", None) is not None
        else type(e).__name__
    )


def control():
    irs = list(csv.DictReader(io.StringIO(edges.get(IRS).content.decode("latin1"))))
    names = s.us72.operating()
    out = {}
    for k in [SUMMIT, CACHE]:
        t = targets(k)
        hits = sum(
            s.normalize(x["NAME"]) == t[0] or " ".join(s.us72.postal(x) or ()) == t[1]
            for x in irs
        )
        out[k] = dict(
            irs_rows=len(irs),
            irs_hits=hits,
            operating_signal=bool(s.terms(t[0]) or t[0] in names),
            same_complete=True,
            kind=s.dd.classify(t[0]),
        )
    return out


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        result = control()
        write(D / "controls.json", result)
