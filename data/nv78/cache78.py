"""Read assessor responses in memory. Persist only comparison results."""

from checks import *
from records import retrieve, web
from affiliation72 import terms, normalize

edges.W = W


def pair(pid):
    soup = web.page("ownership-info", id=pid)
    return normalize(web.field(soup, "Owner")), ut63.postal(
        web.field(soup, "Mailing") or ""
    )


CONFIRMED = {"230440010", "230120211", "231280034"}


def cache():
    rows = (
        read(D / "lots.json.gz")["lots"]
        if not list(W.glob("UT-*.check"))
        else {str(f): read(f) for f in W.glob("UT-*.check")}
    )
    keys = sorted(
        {
            i
            for a in rows.values()
            for i in a.get("blocks", {})
            if re.fullmatch(r"\d\d-\d{3}-\d{4}", i)
        }
    )
    fields = "tax_id,owner_name,owner_address1,owner_address2,owner_city_state_zip"
    d = retrieve(
        dd.SOURCES["Cache"],
        f="json",
        where="tax_id IN ("
        + ",".join(map(repr, keys + [i.replace("-", "") for i in keys]))
        + ")",
        outFields=fields,
        returnGeometry="false",
    ).json()
    assert not d.get("exceededTransferLimit")
    candidates = {}
    for feature in d["features"]:
        v = feature["attributes"]
        pid = v["tax_id"].replace("-", "")
        addr = " ".join(v[k] or "" for k in fields.split(",")[2:])
        value = (
            normalize(v["owner_name"]),
            (
                ut63.postal(addr)
                if v["owner_address1"] and v["owner_city_state_zip"]
                else None
            ),
        )
        candidates.setdefault(pid, set()).add(value)
    with patch.object(web, "get", retrieve), ThreadPoolExecutor(5) as pool:
        groups = list(pool.map(web.controls, web.TERMS))
        assert all(groups[:3])
        ids = sorted(set.union(*groups) | CONFIRMED)
        print("Control count", len(ids), flush=True)
        refs = list(pool.map(pair, ids))
        assert len(refs) >= 77 and all(all(v) for v in refs)
    confirmed = [v for pid, v in zip(ids, refs) if pid in CONFIRMED]
    assert len(confirmed) == len(CONFIRMED)
    names = us72.operating()
    exempt = list(
        csv.DictReader(
            io.StringIO(
                edges.get("https://www.irs.gov/pub/irs-soi/eo_ut.csv").content.decode(
                    "latin1"
                )
            )
        )
    )
    out = {}
    for i in keys:
        values = candidates.get(i.replace("-", ""), set())
        name, addr = next(iter(values)) if len(values) == 1 else (None, None)
        matches = ut63.comparison((name, addr), refs)
        out[i] = dict(
            confirmed_match=any(ut63.comparison((name, addr), confirmed).values()),
            comparable=bool(name and addr),
            entity_match=matches["record_match"],
            mailing_match=matches["unit_match"],
            affiliation_signal=bool(
                any(matches.values())
                or terms(name)
                or name in names
                or "powder mtn" in (name or "")
            ),
            irs=sorted(
                {
                    us72.category(r, names)
                    for r in exempt
                    if (name and normalize(r["NAME"]) == name)
                    or (
                        addr
                        and ut63.postal(
                            " ".join(r[k] for k in ("STREET", "CITY", "STATE", "ZIP"))
                        )
                        == addr
                    )
                }
            ),
        )
    write(W / "cache", out)
    write(W / "control-count", len(refs))
    print(
        len(out),
        sum(v["comparable"] for v in out.values()),
        sum(v["affiliation_signal"] for v in out.values()),
    )


if __name__ == "__main__":
    cache()
