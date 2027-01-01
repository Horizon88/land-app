"""Recorded identity only. County comparison keys never leave this process."""

from mechanics102 import same

from peaks import *
import re, itertools
from collections import Counter
from snowrecon_neighbour_evidence import access, travel
from snowrecon_ut_blocks_finish import contact
from snowrecon_search_gate2 import EXCLUDED
from snowrecon_owner_blocks import overlap
from snowrecon_rank_mt55 import width


def prior():
    out = {k: "#590 and Idaho dossiers" for k in read(US / "id79/lots.json")}
    for k in read(Path("data/snowrecon_us_id79/records.json")):
        for i in k.split("+"):
            out[i] = "#590"
    for t in read(US / "id95/Salmon/contacts.json")["Custer"]["traces"].values():
        for i in t["share"]:
            out[i] = "id95/Salmon"
    return dict(out, RP57N03W030001A="Bonner #2", RP38N14E270010A=EXCLUDED)


def identity(a):
    n = " ".join(" ".join(str(v or "").upper().split()) for v in a).strip()
    if not n or re.fullmatch(
        "[-*0-9 .]+|UNKNOWN|PRIVATE|REDACTED|UNAVAILABLE|WITHHELD|N/A|CONFIDENTIAL|EXEMPT",
        n,
    ):
        return "", "ownership_unverified"
    if re.search(
        r"\b(USA|USFS|USDA|U S A|UNITED STATES|STATE OF IDAHO|CITY OF|COUNTY OF|TRIBE|FOREST SERVICE|DEPT OF|IDAHO STATE|PUBLIC LAND|BUREAU OF)\b",
        n,
    ):
        return "", "public review"
    return n, (
        "entity"
        if re.search(r"\b(LLC|INC|LLP|LTD|CORP|CO|COMPANY|LP)\b", n)
        else "trust" if "TRUST" in n else "other recorded"
    )


def compare(c, ids):
    url = next(u for k, u, s, b in jobs() if k == c)
    fs = read(folder(c) / "fields")
    cols = {f.upper(): f for f in fs}
    oid = fs[0]
    pid = {"Custer": "Parcel_ID", "Clark": "Parcel_ID"}.get(
        c, SERVICES.get(c, (None, "PARCEL_ID"))[1].split(",")[0]
    )
    fields = {
        "Idaho": "ML_OWNR_NM",
        "Clark": "Owner",
        "Custer": "Owner",
        "Clearwater": "Owner1,Owner2",
    }.get(c, COMPARE.get(c, "OWNER1,OWNER2"))
    keep = [cols[f.upper()] for f in fields.split(",") if f.upper() in cols]
    pid = cols[pid.upper()]
    out = {}
    for j in range(0, len(ids), 750):
        batch = ids[j : j + 750]
        features = api(
            url,
            objectIds=",".join(map(str, batch)),
            outFields=",".join([oid, pid] + keep),
            returnGeometry="false",
        )["features"]
        for f in features:
            a = f["attributes"]
            out[int(a[oid])] = (
                str(a[pid] or "").strip(),
                *identity([a[k] for k in keep]),
            )
        assert set(batch) <= out.keys()
    return out


def bounds(p, layers):
    report = {}
    private = p
    b = p.envelope.buffer(2).envelope
    for k, t in layers.items():
        a = cut(t, b)
        g = p.difference(a) if k == "idl" else p.intersection(a)
        o = overlap(p, g)
        depth = o["max_depth_m"] if o else 0
        w = width(g) if o else 0
        report[k] = dict(
            m2=g.area,
            width_m=w,
            depth_m=depth,
            ok=not o or (o["status"] == "strip" and w <= 5 and depth <= 5),
        )
        if o:
            private = private.difference(g)
    return report, private


def rank(c):
    dest = W / (c + ".rank")
    if dest.exists():
        return
    status = {
        int(i): a
        for i, a in read(W / (c + ".heights")).items()
        if a.get("floor_triage")
    }
    clipped = {int(i): sh.from_wkb(h) for i, h in read(W / (c + ".strip")).items()}
    raw = compare(c, sorted(clipped))
    old = prior()
    by = defaultdict(list)
    for i, (pid, key, kind) in raw.items():
        if key and pid and pid not in old:
            by[key].append(i)
    blocks = []
    seen = set()
    notes = {}
    for i in sorted(status):
        pid, key, kind = raw[i]
        if not pid or not key or pid in old:
            notes[i] = old.get(pid, kind if not key else "missing key")
            continue
        if i in seen:
            continue
        group = {i}
        front = [i]
        while front:
            k = front.pop()
            for j in by[key]:
                if (
                    j not in group
                    and clipped[k].intersects(clipped[j])
                    and clipped[k].intersection(clipped[j]).length > 0
                ):
                    group.add(j)
                    front.append(j)
        seen.update(group)
        g = sh.union_all([clipped[k] for k in group])
        qualified = [
            k for k in group & status.keys() if status[k]["fit"]["floor_m"] is not None
        ]
        best = max(
            qualified or (group & status.keys()), key=lambda k: status[k]["high_m"]
        )
        r = status[best]
        floor = r["fit"]["floor_m"]
        rise = r["high_m"] - floor if floor is not None else None
        blocks.append(
            dict(
                county=c,
                kind=kind,
                corner=best,
                parts=sorted(group),
                area_m2=g.area,
                high_m=r["high_m"],
                fit=r["fit"],
                rise_m=rise,
                priority=g.area * rise if rise is not None else None,
            )
        )
    write(dest, dict(blocks=blocks, notes=notes))
    print(
        c,
        len(status),
        len(blocks),
        sum((b["rise_m"] or 0) > 0 for b in blocks),
        flush=True,
    )


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        for p in sorted(W.glob("*.heights")):
            rank(p.stem)
