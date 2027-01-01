"""Attach anonymous assessment flags and keep terrain diagnostics separate from identity."""

from corners105 import *
from summary76 import meter
import shutil, sys


def evidence():
    groups = read(D / "blocks.json")
    for c, b in groups.items():
        lots = b["lots"]
        oid = read(folder(c) / "fields")[0]
        val, *imps = {
            "Blaine": ["Ttl_MktVal", "Ttl_ResVal", "Ttl_ComVal", "Ttl_MfdVal"],
            "Idaho": ["PS_TOT_VAL", "PS_IMP_VAL"],
            "Camas": ["VAL_TOTAL", "VAL_IMPVTS"],
            "Washington": ["VAL_TOTAL", "VAL_IMPVTS"],
        }.get(c, ["PM_TOT_VAL", "PM_IMP_VAL"])
        u = next(j[1] for j in jobs() if j[0] == c)
        resp = api(
            u,
            objectIds=",".join(lots),
            outFields=",".join([oid, val] + imps),
            returnGeometry="false",
        )["features"]
        assert len(resp) == len(lots)
        for f in resp:
            a = {
                k: str(v).strip().replace(",", "") if v is not None else ""
                for k, v in f["attributes"].items()
            }
            r = lots[str(a[oid])]
            if a[val] not in ("", None):
                r["value"] = float(a[val]) >= 1000000
            if any(float(a[k] or 0) > 0 for k in imps):
                r["built"] = "improvement flag"
            elif all(a[k] not in ("", None) for k in imps):
                r["built"] = "no positive improvement value"
        geo = {i: sh.from_wkb(h) for i, h in read(W / (c + ".gaps")).items()}
        for s in b["layouts"]:
            if s["status"] not in ("ownership_unverified", "missing parcel key"):
                continue
            keys = list(map(str, s["parts"]))
            if set(keys) - geo.keys():
                geo.update({str(i): p for i, p in rows(c) if str(i) in keys})
            names = ["ID|" + c + "|" + i for i in keys]
            s["terrain"] = evaluate(
                sh.union_all([geo[i] for i in keys]),
                names,
                {n: dict(cuts=lots[i]["sources"]) for n, i in zip(names, keys)},
                2,
            )
            print(c, s["terrain"]["status"], flush=True)
    safe(groups)
    write(D / "blocks.json", groups)
    sources = {
        c: dict(read(W / (c + ".catalog")), status="no_open_parcel_geometry")
        for c in ["Butte", "Lemhi"]
    }
    sources["Butte"]["search_geometry"] = "esriGeometryPoint"
    sources["Lemhi"]["prior_partial_features"] = 192
    safe(sources)
    write(D / "sources.json", sources)


def finish():
    logs = {k: (W / k).read_text().split() for k in ("root", "before", "df")}
    stats = meter(W)
    assert (
        len(logs["root"]) == len(logs["before"]) <= len(logs["df"])
        and min(map(int, logs["before"])) >= 6 * 2**20
        and stats["acquired_bytes"] < 2**30
    )
    print(stats, len(logs["root"]))
    out = dict(
        **logs,
        **stats,
        requests=len(logs["root"]),
        extra_preflight_checks=len(logs["df"]) - len(logs["root"])
    )
    safe(out)
    write(D / "disk.json", out)
    if (
        not (W / "id105-scratch").is_file()
        or W.is_symlink()
        or W.resolve().parent != Path.cwd() / ".west"
    ):
        raise RuntimeError("scratch mismatch")
    shutil.rmtree(W)


if __name__ == "__main__":
    if "finish" in sys.argv:
        finish()
    else:
        with patch.object(edges.requests, "request", guard102):
            evidence()
