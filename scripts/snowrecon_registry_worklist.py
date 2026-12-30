"""Offline registry questions. The public ledger never imports the private file."""

import argparse, csv, hashlib, io, json, os, socket
from collections import Counter, defaultdict
from contextlib import contextmanager
from itertools import combinations
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote
import shapely as sh
import snowrecon_core as core
import snowrecon_inputs as inputs
from snowrecon_handoff_audit import digest

ROOT = inputs.ROOT


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


BASE = "598ba6f1acdb79988f886c215ed2ec29a244a656"
FOREST = BASE
FOREST_FILE = "docs/snowrecon_forest_review.json"
REPORT = ROOT / "docs/snowrecon_registry_worklist.json"
CSV = ROOT / "data/snowrecon_registry_worklist.csv"
CATEGORIES = ("airstrip", "public", "airline", "major", "town", "city50k", "city100k")
QUESTIONS = (
    "Q-OWN-TYPE",
    "Q-CHIMOKU",
    "Q-HOAN",
    "Q-DOYU",
    "Q-SKI-LEASE",
    "Q-KOKUYU-LEASE",
    "Q-SAME-OWNER",
    "Q-ENCUMBRANCE",
    "Q-SALE",
)
TARGETS = ("yotei", "niseko", "rusutsu", "furano")
UNKNOWN = "not in inventory"
LIMIT = 9


@contextmanager
def offline():
    def deny(*args, **kwargs):
        raise RuntimeError("offline only")

    with patch.object(socket.socket, "connect", deny), patch.object(
        socket.socket, "connect_ex", deny
    ), patch.object(socket.socket, "sendto", deny), patch.object(
        socket, "getaddrinfo", deny
    ):
        yield


def private_path(folder):
    folder = Path(folder).expanduser().resolve()
    require(
        folder != ROOT
        and ROOT not in folder.parents
        and not any((p / ".git").exists() for p in [folder, *folder.parents]),
        "private directory must be outside Git",
    )
    p = folder / "registry_answers_template.csv"
    require(not p.is_symlink(), "private path symlink")
    return p


def template(data, folder):
    p = private_path(folder)
    try:
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if p.exists():
            with p.open() as f:
                keys = [v["fingerprint"] for v in csv.DictReader(f)]
            require(
                keys == list(data["lots"]),
                "existing private template differs, refusing overwrite",
            )
            return p
        with os.fdopen(
            os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), "w"
        ) as f:
            w = csv.writer(f)
            w.writerow(["fingerprint", *QUESTIONS])
            for k in data["lots"]:
                w.writerow([k, *[""] * len(QUESTIONS)])
        return p
    except OSError:
        print("Skipped private file", p)


def question_codes(*, forest, doyu, ski, national, adjacent, hoan):
    conditions = [
        True,
        True,
        forest in ("forest_review", "sliver_review") or bool(hoan),
        doyu,
        ski,
        national,
        adjacent,
        True,
        True,
    ]
    return [q for q, yes in zip(QUESTIONS, conditions) if yes]


def travel(access, key):
    if key not in access["plots"]:
        return {k: UNKNOWN for k in CATEGORIES}
    r = access["plots"][key]
    return {k: r[2 * i + 1] / 10 for k, i in zip(CATEGORIES, (0, 1, 3, 5, 6, 9, 10))}


def priority(site):
    return (
        not site["lookup_now"],
        len(site["needs"]),
        site["lot_count"],
        -len(set(site["views"]) & set(TARGETS)),
        min(site["km"].values(), default=float("inf")),
        {"compared": 0, "forest_review": 1, "sliver_review": 1}.get(site["forest"], 2),
        not site["both"],
        site["id"],
    )


def exclusion(count, reduced=False):
    if count > LIMIT:
        return "10+ lots · not pitched"
    if reduced:
        return "superseded by smaller audited configuration"


def record(raw, commit=BASE, unmerged=False):
    return dict(
        sha256=hashlib.sha256(raw).hexdigest(),
        commit=commit,
        source_unmerged=unmerged,
        rows=0,
    )


def fields(r):
    return [r["所在"], str(r["地番"])]


def assemble(raw, unmerged):
    collections = {}
    sources = {FOREST_FILE: record(raw, FOREST, unmerged)}
    evidence = json.loads(raw)
    forests = evidence["footprints"]

    def read(name):
        path = "docs/snowrecon_" + name + ".json" if "/" not in name else name
        body = (ROOT / path).read_bytes()
        sources[path] = record(body)
        d = json.loads(body)
        field = {
            "view_first": "lifts",
            "candidate_book_v2": "groups",
            "hb035_tomamu": "lots",
            "sweetgrass_niseko": "trials",
            "furano_verified": "audits",
        }.get(name) or next(k for k in ("sites", "plots", "cards", "rows") if k in d)
        collections[path] = d[field]
        sources[path].update(rows=len(d[field]), collection=field)
        return d

    access = read("access")
    stories = read("story")["plots"]
    lifts = read("view_first")["lifts"]
    book = read("candidate_book_v2")
    meta = {x["id"]: x for x in book["groups"]}
    hb = read("hb035_tomamu")
    ring = {r["hash"]: r for r in hb["lots"]}
    shapes = {}
    lots = {}
    sites = {}
    excluded = []
    ledger = {}
    amx = {}
    audited_keys = {}

    def add(ident, row, parts, *, lane=None, role=None, story=None, kind="site"):
        count = len(parts)
        if exclusion(count):
            return
        town = row.get("town", row.get("municipality"))
        keys = []
        for p in parts:
            g = sh.geometry.shape(p["geometry"])
            k = digest(g)
            if p.get("hash"):
                require(p["hash"] == k, "fingerprint drift " + ident)
            keys.append(k)
            shapes[k] = g
            area = p.get("area_m2", p.get("area"))
            lot = lots.setdefault(
                k,
                dict(
                    town=town,
                    place=p["所在"],
                    number=str(p["地番"]),
                    area_m2=area,
                    sites=[],
                    adjacent=[],
                    audit="MOJ 2026",
                    geometry=p["geometry"],
                ),
            )
            require(
                [lot["place"], lot["number"]] == fields(p) and lot["town"] == town,
                "identity " + ident,
            )
            if lot["area_m2"] is None:
                lot["area_m2"] = area
            if p.get("overlaps"):
                lot["overlaps"] = p["overlaps"]
            for name in ("hoan", "kokuyu"):
                if row.get(name + "_pct") == 0:
                    lot[name + "_m2"] = 0
                if name in p.get("overlaps", {}):
                    lot[name + "_m2"] = p["overlaps"][name][0]
                if name + "_m2" in p:
                    lot[name + "_m2"] = p[name + "_m2"]
            if ident not in lot["sites"]:
                lot["sites"].append(ident)
        require(count == len(set(keys)), "duplicate parcel")
        if ident in sites:
            require(set(keys) == set(sites[ident]["lots"]), "ambiguous site " + ident)
            return
        info = meta.get(ident, {})
        source = story or ident
        target = (
            source
            if source in stories
            else next(
                (s for s in stories if s.startswith("SG-") and s[3:] == ident[:12]),
                None,
            )
        )
        story_link = (
            "index.html?plot=" + quote(target) + "#snowrecon-" + stories[target]["tab"]
            if target
            else None
        )
        inventory = target or source
        km = row.get("km", {})
        g = sh.union_all([shapes[k] for k in keys])
        # A straight-line join on existing geometry and pinned lift nodes only.
        km = {
            t: (
                km[t]
                if isinstance(km, dict) and isinstance(km.get(t), (float, int))
                else core.hav_km(g.centroid.coords[0][::-1], lifts[t]["point"][::-1])
            )
            for t in TARGETS[1:]
        }
        f = forests.get("+".join(sorted(keys)), {})
        needs = list(row.get("needs", []))
        lane = lane or row.get("lane", "base")
        if "verify-doyu" in needs:
            lane = "verify-doyu"
        viewdata = row.get("view") or {}
        views = (
            row.get("view_targets")
            or viewdata.get("clear", [])
            or row.get("visible", [])
        )
        snow = row.get("snow") or info.get("snow", {})
        both = row.get("both", row.get("snow_robust", False)) or (
            isinstance(snow, dict)
            and all(
                isinstance(snow.get(s), dict) and snow[s].get("verdict") == "pass"
                for s in ["G02-12", "G02-22"]
            )
        )
        record = dict(
            id=ident,
            town=town,
            lots=keys,
            lot_count=count,
            needs=needs,
            lane=lane,
            kind=kind,
            views=views,
            km=km,
            both=bool(both),
            lookup_now=bool(info.get("lookup_now")),
            travel=travel(access, inventory),
            story=story_link,
            forest=f.get("status", "not in inventory"),
            region=f.get("region"),
            differences=f.get("differences", []),
            roles=role or row.get("roles", {}),
            status=row.get("status", row.get("tier", lane)),
        )
        if row.get("views") and isinstance(row["views"], dict):
            record["views"] = [
                t for t, v in row["views"].items() if v.get("ground") == "clear"
            ]
        if row.get("avoidance"):
            record["steep"] = row["avoidance"]["verdict"]
        if row.get("vertical") and isinstance(row["vertical"], dict):
            record["vertical"] = row["vertical"]
        if row.get("bankei"):
            record["bankei"] = row["bankei"]
        for field in (
            "miss",
            "steep",
            "review",
            "discretion",
            "shortfalls",
            "seams",
            "steep_test",
            "steep_m",
        ):
            if row.get(field) is not None and field not in record:
                record[field] = row[field]
        sites[ident] = record

    def mapped_site(r):
        add(r["id"], r, r["map"]["parcels"])

    reductions = {x["id"]: x["site"] for x in read("lot_min")["rows"] if "site" in x}
    for x in reductions.values():
        mapped_site(x)
    decision_cards = read("decisions")["cards"]
    decision_ids = {r["id"] for r in decision_cards}
    for x in (
        book["groups"]
        + decision_cards
        + sum(
            [
                read(n)["sites"]
                for n in (
                    "g02_22_resume",
                    "niseko_g02_22",
                    "fringe_g02_22",
                    "backlog_105",
                    "backlog_106",
                )
            ],
            [],
        )
    ):
        if x["id"] in sites:
            continue
        mapped_site(x)
    batch = read("data/snowrecon_batch.json")["plots"]
    batch_ids = sorted(
        {
            x["id"]
            for x in csv.DictReader((ROOT / "data/snowrecon_handoff_batch.csv").open())
        }
    )
    for ident in batch_ids:
        x = batch[ident]
        add(
            ident,
            x,
            [dict(p, geometry=g) for p, g in zip(x["parcels"], x["parcel_geometries"])],
        )
    sweet = read("sweetgrass_niseko")

    def sgparts(keys):
        return [
            dict(
                sweet["parcels"][k],
                hash=k,
                hoan_m2=sweet["parcels"][k]["restricted_m2"],
                kokuyu_m2=sweet["parcels"][k]["national_m2"],
            )
            for k in keys
        ]

    for x in sweet["trials"]:
        if x.get("outline") in sweet["sites"]:
            add(x["outline"], x, sgparts(x["lots"]))
    for x in read("discretion_sweep")["rows"]:
        if x["gates"].get("audit") is True and x["lane"] != "pending_moj":
            add(x["id"][:12], x, sgparts(x["lots"]))
    biei = read("furano_verified")
    for name in (
        "verified_fringe",
        "furano_verified_cards",
        "sapporo_verified",
        "yubari_ring_cards",
    ):
        d = read(name)
        rows = list(d.get("sapporo", [])) + list(d.get("cards", []))
        rec = (
            dict(biei["towns"]["美瑛町"]["records"])
            if name == "furano_verified_cards"
            else {}
        )
        for t in d.get("towns", d.get("wards", {})).values():
            rec.update(t.get("records", {}))
            rows.extend(
                x for x in t.get("sets", t.get("rows", [])) if x.get("id") in d["sites"]
            )
        for x in rows:
            require(x["audit"], "audit")
            parts = []
            for i, (k, p) in enumerate(zip(x["lots"], x["refs"])):
                v = x["details"][i] if "details" in x else rec[k]
                parts.append(
                    dict(
                        p,
                        hoan_m2=v.get("overlaps", {}).get("hoan", [0])[0],
                        kokuyu_m2=v.get("overlaps", {}).get("kokuyu", [0])[0],
                        hash=k,
                        geometry=d["shapes"][k],
                        area_m2=v.get("area"),
                        overlaps=v.get("overlaps", {}),
                    )
                )
            add(
                x["id"],
                x,
                parts,
                lane="verify-doyu" if d.get("listed", {}).get(x["town"]) else None,
            )
            if isinstance(x.get("amx"), list):
                amx["+".join(sorted(x["amx"]))] = x["id"]
                audited_keys[x["id"]] = dict(zip(x["amx"], x["lots"]))
    for x in biei["audits"]:
        if x["audit"]:
            amx[x["amx"]] = x["site"]

    def ringpart(p):
        return dict(
            p["ref"],
            hash=p["hash"],
            geometry=p["geometry"],
            area_m2=p["area"],
            overlaps=p["overlaps"],
        )

    for x in hb["blocks"]:
        if x["status"] == "not_uphill":
            continue
        ps = [hb["lots"][i] for i in x["lots"]]
        add(
            x["id"],
            dict(x, town=hb["identity"]["town"]),
            [ringpart(p) for p in ps],
            role={p["hash"]: x["roles"].get(str(p["key"]), []) for p in ps},
            story="HB-035",
            kind="ring block",
        )
    for k, p in ring.items():
        if k not in lots:
            add(
                k,
                dict(
                    town=hb["identity"]["town"],
                    needs=["registry review"],
                    status=p["kind"],
                ),
                [ringpart(p)],
                story="HB-035",
                kind="ring enquiry",
                role={k: ["ring " + str(p["ring"])]},
            )
        lots[k].update(
            ring=p["ring"],
            ski_m2=p["ski_m2"],
            ski_m=p["ski_m"],
            touches=p["touches"],
            hoan_m2=p["overlaps"].get("hoan", [0])[0],
            kokuyu_m2=p["overlaps"].get("kokuyu", [0])[0],
            class_status=p["kind"],
            ski_pct=p["ski_pct"],
            stand2014_m2=p["forest2014_m2"],
        )

        lots[k].update(ski_width_m=p["ski_width_m"], overlaps=p["overlaps"])
    for b in hb["blocks"]:
        if b["id"] in sites:
            s = sites[b["id"]]
            s.update(
                needs=b["needs"],
                travel=b["getting_there_km"],
                roles={
                    hb["lots"][i]["hash"]: b["roles"].get(str(i), []) for i in b["lots"]
                },
            )
    for s in sites.values():
        if s["kind"] == "ring enquiry":
            s.update(travel=sites["HB-035"]["travel"], travel_origin="HB-035")
    sources[FOREST_FILE].update(rows=len(forests), collection="footprints")
    packets(sources, sites, lots, ledger, excluded, amx, audited_keys)
    collections[FOREST_FILE] = forests
    for path, rows in collections.items():
        # Supporting tables use one-based positions, including dictionary insertion order.
        mapped = ledger[path] = {}
        omitted = defaultdict(list)
        for i, (key, x) in enumerate(
            rows.items() if isinstance(rows, dict) else enumerate(rows), 1
        ):
            field = sources[path]["collection"]
            why = "outside candidate packets"
            if path == FOREST_FILE:
                keys = key.split("+")
                if not all(k in lots for k in keys):
                    keys = []
                why = "other inventory footprints"
            elif field == "lifts":
                keys = list(lots)
            elif field == "lots":
                keys = [x["hash"]]
            else:
                if isinstance(x, str):
                    ident = x
                elif isinstance(rows, dict):
                    ident = key
                else:
                    ident = x.get("id") or x.get("site") or x.get("outline")
                if field == "trials":
                    ident = x.get("outline")
                    why = "screen only · " + str(x.get("gate") or x.get("status"))
                if "discretion_sweep" in path:
                    ident = amx.get(ident, ident[:12])
                if "lot_min" in path and "site" not in x:
                    ident = None
                    why = "no reduced site"
                if isinstance(x, dict) and x.get("map"):
                    n = len(x["map"]["parcels"])
                    if exclusion(n) or (
                        ident in sites and n > sites[ident]["lot_count"]
                    ):
                        why = exclusion(n, True)
                        ident = None
                keys = sites.get(ident, {}).get("lots", [])
                if path == inputs.BATCH and key not in batch_ids:
                    keys = []
                if field == "plots" and key == "HB-035":
                    keys = list(ring)
                if field == "plots" and not keys and key.startswith("SG-"):
                    keys = next(
                        (v["lots"] for k, v in sites.items() if k[:12] == key[3:]), []
                    )
            if keys:
                mapped[str(i)] = dict(lots=keys)
            else:
                omitted[why].append(i)
        for reason, indices in omitted.items():
            excluded.append(dict(source=path, rows=indices, reason=reason))
        sources[path].update(included=len(mapped), excluded=len(rows) - len(mapped))
    diag = evidence["diagnostic"]
    for v in diag["lots"]:
        lots[v["hash"]].update(
            hoan_m2=0,
            class11_m2=v["overlap_m2"],
            lot_width_m=v["width_m"],
            strip_width_m=diag["stats"]["differences"][0]["width_m"],
            a13_distance_m=diag["a13_distance_m"],
            alignment=diag["alignment"]["flag"],
        )
    regions = {
        f["town"]: f["region"]
        for f in forests.values()
        if f["status"] == "register_pending_day1"
    }
    for s in sites.values():
        if s["forest"] == UNKNOWN and s["town"] in regions:
            s.update(region=regions[s["town"]], forest="register_pending_day1")

    def connect(a, b, shared=False):
        if shared or shapes[a].boundary.intersection(shapes[b].boundary).length > 0:
            for x, y in ((a, b), (b, a)):
                if y not in lots[x]["adjacent"]:
                    lots[x]["adjacent"].append(y)

    for keys in [r["lots"] for r in sites.values()] + [ring]:
        for a, b in combinations(keys, 2):
            connect(a, b)
    # The archived projected boundary lengths retain short edges that
    # disappear when published vector coordinates are rounded.
    for k, p in ring.items():
        if p["ring"] == 1 and p["shared_m"] > 0:
            connect(k, hb["lots"][0]["hash"], shared=True)
    interfaces = {k for k, p in ring.items() if lots[k]["kokuyu_m2"] and p["ski_m2"]}
    for k, l in lots.items():
        l["adjacent"].sort()
        l["sites"].sort(key=lambda i: priority(sites[i]))
        best = sites[l["sites"][0]]
        refs = [sites[i] for i in l["sites"]]
        f = forests.get(k, {})
        status = f.get("status", best["forest"])
        for flag in ("sliver_review", "forest_review"):
            if not f and any(s["forest"] == flag for s in refs):
                status = flag
        if "class11_m2" in l:
            status = "forest_review" if l["class11_m2"] else "compared"
        if f.get("a13_m2") is not None:
            l.setdefault("hoan_m2", f["a13_m2"])
        # Batch.filter_lots rejects any positive A13 08/10 intersection.
        # Preserve the distinction between that screen and direct measurements.
        # The decision deck and resume audit use the same whole-lot filter
        # (check_snowrecon_polygons and check_snowrecon_g02_22_resume).
        if any(
            i in batch_ids or i.startswith("R93-") or i in decision_ids
            for i in l["sites"]
        ):
            l["a13_basis"] = "batch.filter_lots"
            l.setdefault("hoan_m2", 0)
            l.setdefault("kokuyu_m2", 0)
        for field in ("hoan_m2", "kokuyu_m2"):
            l.setdefault(field, None)
        doyu = any(s["lane"] == "verify-doyu" for s in refs)
        ski = k in ring or bool(l.get("ski_m2") or l.get("touches"))
        national = bool(interfaces.intersection([k, *l["adjacent"]]))
        codes = question_codes(
            forest=status,
            doyu=doyu,
            ski=ski,
            national=national,
            adjacent=l["adjacent"],
            hoan=l["hoan_m2"] or (l.get("stand2014_m2") or {}).get("protection"),
        )
        review = (
            ski
            or doyu
            or "Q-HOAN" in codes
            or any(s["status"] == "sliver_review" for s in refs)
        )
        l.update(
            priority="P2" if review else "P1",
            questions=codes,
            best=best["id"],
            forest=status,
            region=f.get("region", best["region"]),
            forest_scope="lot" if f or "class11_m2" in l else "site",
            differences=f.get("differences", []),
            national_interface=national,
            source_unmerged=unmerged,
            sale="unknown",
        )
    lots = dict(
        sorted(
            lots.items(),
            key=lambda item: (
                item[1]["priority"],
                priority(sites[item[1]["best"]]),
                item[0],
            ),
        )
    )
    return dict(
        sources=sources,
        sites=sites,
        lots=lots,
        ledger=ledger,
        excluded=excluded,
        priorities={
            p: sum(l["priority"] == p for l in lots.values())
            for p in ("P1", "P2", "P3")
        },
        questions=Counter(q for l in lots.values() for q in l["questions"]),
    )


def packets(sources, sites, lots, ledger, excluded, amx, audited_keys):
    identity = {(l["town"], l["place"], l["number"]): k for k, l in lots.items()}
    require(len(identity) == len(lots), "ambiguous reference")
    data = ROOT / "data"
    paths = set(data.glob("snowrecon_handoff_*.csv")) | set(
        data.glob("snowrecon_*pending_moj*.csv")
    )
    paths.update(
        data / ("snowrecon_" + tag + ".csv")
        for tag in "candidate_book day1_lookup sweetgrass_niseko verified_fringe furano_verified sapporo_verified hb035_tomamu_blocks yubari_ring yubari_ring_review discretion_sweep niseko_midlot furano_rusutsu_fringe".split()
    )
    for path in sorted(paths):
        name = str(path.relative_to(ROOT))
        raw = path.read_bytes()
        rows = list(csv.DictReader(io.StringIO(raw.decode())))
        tag = path.stem[10:]
        counts = Counter(r.get("id", r.get("fingerprint")) for r in rows)
        mapped = ledger[name] = {}
        for i, r in enumerate(rows, 1):
            ident = next(
                (
                    r[f]
                    for f in (
                        "group",
                        "outline",
                        "site",
                        "id",
                        "fingerprint",
                        "reserved_id",
                        "lot_or_set",
                    )
                    if f in r
                ),
                "",
            )
            reason = None
            keys = []
            if "pending_moj" in tag:
                token = r.get("footprint", r.get("id", r.get("geometry_sha256")))
                ident = amx.get("+".join(sorted(token.split("+"))), amx.get(token[:16]))
                keys = sites[ident]["lots"]
                if tag == "discretion_sweep_pending_moj":
                    keys = [audited_keys[ident][r["geometry_sha256"]]]
            elif tag == "handoff_exclusions":
                reason = r["decision"] + " " + r["failed"]
            elif tag == "hb035_tomamu_blocks":
                if r["status"] == "not_uphill":
                    reason = "not_uphill"
                else:
                    keys = sites[ident]["lots"]
            elif tag == "yubari_ring_review":
                if ident in lots:
                    keys = [ident]
                elif ident in sites:
                    keys = sites[ident]["lots"]
                else:
                    reason = "boundary screen only · no qualifying audited site"
            else:
                reason = exclusion(
                    int(r.get("lot_count", counts[ident])), r.get("in_primary") == "no"
                )
                k = identity.get((r.get("municipality", r.get("town")), *fields(r)))
                if not reason:
                    if ident in sites and k in sites[ident]["lots"]:
                        for col in (
                            "lot_sha256",
                            "lot_fingerprint",
                            "lot",
                            "parcel_hash",
                            "hash",
                        ):
                            if r.get(col):
                                require(k == r[col], name + " fingerprint")
                        keys = [k]
                    elif ident in sites and len(sites[ident]["lots"]) < counts[ident]:
                        reason = exclusion(0, True)
                    else:
                        raise ValueError((name, i, ident, k))
            if keys:
                mapped[str(i)] = dict(site=ident, lots=keys)
            else:
                require(reason, "missing explanation")
                excluded.append(dict(source=name, row=i, ref=ident, reason=reason))
        sources[name] = dict(
            record(raw),
            rows=len(rows),
            included=len(mapped),
            excluded=len(rows) - len(mapped),
        )


def export(data):
    for k, l in data["lots"].items():
        s = data["sites"][l["best"]]
        yield dict(
            priority=l["priority"],
            fingerprint=k,
            town=l["town"],
            所在=l["place"],
            地番=l["number"],
            area_m2=l["area_m2"],
            audit=l["audit"],
            sites=" ".join(l["sites"]),
            best=l["best"],
            role=" ".join(s["roles"].get(k, [])) or UNKNOWN,
            lot_count=s["lot_count"],
            needs=" + ".join(s["needs"]),
            lane=s["lane"],
            forest=l["forest"],
            scope=l["forest_scope"],
            region=l["region"],
            hoan_m2=l["hoan_m2"],
            kokuyu_m2=l["kokuyu_m2"],
            class11_m2=l.get("class11_m2"),
            strip_width_m=l.get("strip_width_m"),
            alignment=l.get("alignment"),
            questions=" ".join(l["questions"]),
            peer_keys=" ".join(l["adjacent"]),
            sale=l["sale"],
            views=" ".join(s["views"]),
            **{t + "_km": v for t, v in {**s["km"], **s["travel"]}.items()},
            travel_origin=s.get("travel_origin", s["id"]),
            story=s["story"],
            map_link="https://raw.githack.com/Horizon88/land-app/main/docs/snowrecon_registry_worklist.html#"
            + s["id"],
            source_unmerged=l["source_unmerged"]
        )


def packet(data):
    rows = list(export(data))
    f = io.StringIO()
    w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return f.getvalue()


def build():
    with offline():
        data = assemble((ROOT / FOREST_FILE).read_bytes(), False)
        CSV.write_text(packet(data))
        REPORT.write_text(
            json.dumps(
                inputs.stamped(inputs.REGISTRY_WORKLIST, data),
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )
            + "\n"
        )
        print(len(data["lots"]), "lots", data["priorities"], dict(data["questions"]))
        return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", required=True)
    parser.parse_args()
    folder = os.getenv("SNOWRECON_PRIVATE_DIR", "~/snowrecon_private")
    private_path(folder)
    template(build(), folder)
