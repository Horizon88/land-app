"""Decision packet. Only join frozen survey records. Never call search or acquisition."""

import json, hashlib
import shapely as sh
from check_snowrecon_r147 import read, inp

STATUS = "road review — awaiting Edmund"
UNKNOWN = "not measured"
QUESTIONS = [
    [
        546,
        "The 小樽 snow verdict by year: is it enough to order the four-lot lookup (¥1,320), or should we wait?",
        "小樽 wait · Run 143 · snow evidence only",
    ],
    [
        552,
        "伊達: if it is reportable, should the G02-22 hold be revisited for this site, and should its registry lookup be priced?",
        "伊達 hold · six Run 144 records · snow",
    ],
    [
        580,
        "The decision table keeps the 1,000 m criterion. Which way, if any, should count as access?",
        "All road-review rows · road distances and municipal proof",
    ],
    [
        646,
        "Is the 5.311999785798363 m deficit worth reconsidering the 80 m minimum?",
        "H8003 and Run 156–157 · lift gain",
    ],
    [
        645,
        "Terrain-ready hills blocked by missing archives or unplaced cadastre: should they be pursued (G空間 or a registry map)? Edmund decides.",
        "Otari Onsen · map only",
    ],
]


def pick(x, *names):
    return {k: x[k] for k in names if k in x}


def compact(x):
    return {k: v for k, v in x.items() if not isinstance(v, (list, dict))}


def exposure(segments):
    return {
        k: {
            **compact(v),
            **{
                mode: compact(v[mode])
                for mode in ("raw", "open")
                if isinstance(v.get(mode), dict)
            },
        }
        for k, v in segments.items()
    }


def rank(x):
    return min(x["km"].values()), not x["clear"], x["road"], -x["median"], x["id"]


def shape_id(members):
    return hashlib.sha256(
        sh.normalize(sh.union_all([sh.geometry.shape(g) for g in members])).wkb
    ).hexdigest()


def item(
    town,
    site,
    members,
    area,
    trial,
    base,
    lift,
    road,
    km,
    view,
    travel,
    resorts,
    source,
    link,
    osm,
    **more,
):
    n = len(members)
    assert len(travel) == 7 and base["live"] == "pass" and road > 1000 and n <= 5
    assert lift["line"][0] == base["point"]
    return dict(
        liftBase=lift["line"][0],
        id=shape_id(members),
        town=town,
        site=site,
        count=n,
        area=area,
        point=base["point"],
        **pick(trial, "median", "p25", "votes"),
        lift=compact(lift) if lift else UNKNOWN,
        snow=pick(base, "mesh", "difference", "lower", "lapse", "live", "required"),
        label=trial.get("label")
        or (
            "strict-robust"
            if base["strict"]
            else "wide" if base["wide"] else "methods disagree (live gate pass)"
        ),
        road=road,
        osm=osm,
        km=km,
        clear=view["clear"],
        travel=travel,
        resorts=resorts,
        source=source,
        link=link,
        status=STATUS,
        registry="rule-10 registry check pending",
        legal="unknown",
        plowing="unknown",
        value=UNKNOWN,
        siteOnly=[n, 330 * n],
        **more,
    )


def packet():
    a, b, t, p = map(read, [inp.R149, inp.R150, inp.R148, inp.R147])
    rows = {}
    geometry = {}
    byid = {x["id"]: x for x in t["rows"]}
    for key, z in a["configurations"].items():
        assert z["status"] == "road review"
        v = byid[key]
        g = z["group"]
        members = [a["parcels"][i]["geometry"] for i in g]
        st = t["stations"][z["base"]]
        pair = next(
            y for y in v["pairs"] if y[:3] == [z["base"], z["median"], z["p25"]]
        )
        trial = dict(z, votes=pair[3])
        main = key == str(b["config"])
        lift = a["choices"]["c"]["line"] if main else p["cases"][key]["line"]
        assert st["road"]["m"] == z["public"]
        more = {}
        if lift["line"][0] != st["point"]:
            more["excludedStation"] = dict(
                point=st["point"], road=z["public"], station=z["base"]
            )
            trial = p["cases"][key]
            st = p["stations"][trial["station"]]
            assert any(
                r[1:]
                == [trial["median"], trial["p25"], trial["votes"], trial["station"]]
                for r in trial["review"]
            )
        way = str(st["road"]["way"])
        if main:
            q = b["choices"]["c"]
            more = dict(
                neighbours=len(b["neighbours"]),
                access=q["access"]["total"],
                cat=compact(q["cat"]),
                runout=exposure(b["a4"]["exposure"]["c"]),
                screen=b["resort"]["site"],
                scenarios={k: [x["lookups"], x["yen"]] for k, x in b["counts"].items()},
                alternatives={
                    k: dict(
                        road=y["evidence"]["m"],
                        osm=pick(a["choices"][k]["road"], "osm", "way"),
                        status="unconfirmed OSM" if k == "b" else "confirmed public",
                        lift=compact(a["choices"][k]["line"]),
                        modelledWay=y["access"]["metres"],
                        **pick(y, "median", "p25", "votes", "snow"),
                        access=y["access"]["total"],
                        cat=compact(y["cat"]),
                        runout=exposure(b["a4"]["exposure"][k]),
                    )
                    for k, y in b["choices"].items()
                },
            )
        x = item(
            "赤井川村",
            z["site"],
            members,
            b["area"] if main else UNKNOWN,
            trial,
            st,
            lift,
            st["road"]["m"],
            v["km"],
            v["view"],
            v["travel"],
            v["resorts"],
            f"R149 configurations/{key} · R148 rows/{key}, stations/{z['base']}"
            + (
                " · R150 C and B"
                if main
                else " · R147 cases/"
                + key
                + " · actual lift station "
                + str(p["cases"][key]["station"])
            ),
            "snowrecon_r150.html#c" if main else "snowrecon_r149.html#trial",
            [way, st["road"]["osm"], t["ways"].get(way, {}).get("status", UNKNOWN)],
            config=key,
            memberAreas=[a["parcels"][i]["area"] for i in g],
            **more,
        )
        if main:
            assert x["id"] == b["id"]
        assert x["id"] not in rows
        rows[x["id"]] = x
        geometry[x["id"]] = members
    c, d, e = map(read, [inp.HOK_B71_R4, inp.HOK_B71_R5, inp.HOK_B71_R5_LEDGER])
    parts = {i: g for x in c["covers"] for i, g in zip(x["group"], x["members"])}
    blocks = {x["id"]: x["block"] for x in c["covers"]}
    anchors = {blocks[x["id"]]: x for x in c["cards"]}

    def nearest(road):
        ways = road.get("ways", {})
        pairs = [(v, k) for k, v in ways.items() if k.startswith("osm/")]
        if not pairs:
            return UNKNOWN
        m, k = min(pairs)
        return [k, m, d["ways"][k]["status"]]

    for v in c["covers"]:
        if v["status"] != "road review":
            continue
        key = v["id"]
        block = v["block"]
        anchor = anchors[block]
        road = v["road"]
        os = road["osm"]
        h = v["terrain"]
        x = item(
            v["town"],
            block,
            v["members"],
            v["area"],
            v["trial"],
            v["trial"]["base"],
            v["lift"],
            road["m"],
            anchor["km"],
            anchor["view"],
            v["travel"],
            v["resorts"],
            "B71 R4 covers/" + key + " · cards block " + block + " · R5 ledger rule10",
            "snowrecon_hok_b71_r4.html#"
            + (key if any(r["id"] == key for r in c["cards"]) else "all"),
            [
                os["way"],
                os["m"],
                d["ways"].get("osm/" + str(os["way"]), {}).get("status", "unknown"),
            ],
            steep=h["stats"],
            neighbours=len(v["contacts"]),
            cat=compact(h["cat"]),
            runout=exposure(h["segments"]),
            screen=pick(
                e["rule10"][key],
                "inside",
                "buildings",
                "development",
                "pistes",
                "lifts",
            ),
            viewBasis="block",
            accessCat=compact(h["access"]),
        )
        assert key == x["id"]
        rows[key] = x
        geometry[key] = v["members"]
    for z in e["trials"]:
        if z["stage"] != "road review":
            continue
        key = z["id"]
        v = next(y for y in d["short"] if y["id"] == key)
        tr = min(
            (y for y in z["trials"] if y["outcome"] == "road review"),
            key=lambda y: (y["roadM"], -y["median"]),
        )
        assert v["m"] == tr["roadM"] and v["median"] == tr["median"]
        if key in rows:
            assert rows[key]["road"] == v["m"]
            rows[key]["source"] += " · R5 same shape"
            continue
        members = [parts[i] for i in z["group"]]
        block = blocks[z["parents"][0]]
        road = e["roads"]["data"][str(tr["base"]["point"])]
        card = next((y for y in d["cards"] if y["id"] == key), None)
        more = {}
        if card:
            h = card["terrain"]
            pp = card["parcels"]
            contacts = list(pp["current"].values())
            more = dict(
                steep=h["stats"],
                cat=compact(h["cat"]),
                access=card["route"]["gate"]["metres"],
                runout=exposure(h["segments"]),
                screen=pick(
                    card["resort"],
                    "inside",
                    "buildings",
                    "development",
                    "lifts",
                    "pistes",
                ),
                neighbours=sum(y.get("member") == False for y in contacts),
                parentOnly=sum("parentOnly" in y for y in contacts),
                scenarios={"access": [pp["count"], pp["yen"]]},
            )
        x = item(
            v["town"],
            block,
            members,
            z["area"],
            tr,
            tr["base"],
            z["fit"]["lines"][tr["indices"][0]],
            v["m"],
            anchors[block]["km"],
            v["view"],
            v["travel"],
            card["resort"]["areas"] if card else UNKNOWN,
            "B71 R5 short, trials and roads/" + key + " · R4 block " + block,
            "snowrecon_hok_b71_r5.html" + ("#" + key if card else "#rank"),
            nearest(road),
            **more,
        )
        assert key == x["id"]
        rows[key] = x
        geometry[key] = members
    return sorted(rows.values(), key=rank), geometry


def atlas(rows):
    out = []

    def scenario(name, eligible, why):
        hits = sorted(eligible, key=rank) if eligible is not None else None
        out.append(
            dict(
                name=name,
                configurations=len(hits) if hits is not None else None,
                sites=len({x["site"] for x in hits}) if hits is not None else None,
                ids=[x["id"] for x in hits] if hits else [],
                best=(
                    pick(
                        hits[0],
                        "id",
                        "town",
                        "km",
                        "clear",
                        "road",
                        "median",
                        "p25",
                        "votes",
                        "label",
                        "registry",
                        "snow",
                    )
                    if hits
                    else None
                ),
                why=why,
            )
        )

    for m in (1500, 2000, 2500):
        scenario(
            f"Confirmed road ≤ {m} m",
            [x for x in rows if x["road"] <= m],
            "Actual lift bases from R147, R149 and B71 R4/R5 road-only configurations. Registry, resort interests, legal access and winter checks remain open. Snow evidence labels stand.",
        )
        excluded = [
            x
            for x in rows
            if x.get("excludedStation", {}).get("road", float("inf")) <= m
        ]
        out[-1].update(
            confirmed=len(out[-1]["ids"]),
            unconfirmed=0,
            previousUnmatched=len(excluded),
            previousMatched=sum(
                "excludedStation" not in x and x["road"] <= m for x in rows
            ),
            excludedStationIds=[x["id"] for x in excluded],
        )
    ways = [
        v["status"]
        for data in (read(inp.R148), read(inp.HOK_B71_R5))
        for v in data["ways"].values()
    ]
    assert set(ways) == {"unknown"}
    scenario(
        "Recognized municipal road",
        [],
        f"R148 and B71 R5 checked {len(ways)} way entries. No route has primary-source confirmation. OSM alone earns no credit.",
    )
    near = read(inp.R156)["discretion"]
    fine = read(inp.R157)
    assert len(near) == 83 and all(x["failures"] for x in near.values())
    bound = max(
        x["component"]["gain"] for x in fine["rows"].values() if "component" in x
    )
    assert bound == 74.68800021420164
    scenario(
        "Lift gain ≥ 75 m",
        [],
        f"R156 retained other failures for all 83. R157 maximum over length-eligible pairs in one connected inset was {bound} m, {80-bound} m below 80. No credit for incomplete terrain.",
    )
    scenario(
        "Lot cap 6, 7 or 8",
        None,
        "R149 and R157 stop at five lots. No cap-only ledger with every other gate measured at six through eight.",
    )
    evidence = []
    for code, v in read(inp.R144)["regions"].items():
        for y in v["rows"]:
            x = y["data"]
            h = x["history"][x["selected"]]
            assert (
                h["needs"] == ["mesh_src=G02-22"] and not h["stops"] and not x["stops"]
            )
            assert (
                h["median"] >= 150
                and h["p25"] >= 135
                and x["votes"] >= 12
                and x["road_m"] <= 1000
                and len(x["lots"]) <= 5
                and h["depth"] >= 159.409882813857
                and not x["piste_contact"]
                and not x["overlap_m2"]
            )
            evidence.append(
                dict(
                    site=code,
                    id=x["id"],
                    town=x["town"],
                    km=x["km"],
                    clear=x["view"]["clear"],
                    road=x["road_m"],
                    median=h["median"],
                    p25=h["p25"],
                    votes=x["votes"],
                    snow=pick(h, "mesh", "depth", "lower"),
                    label=y["outcome"],
                    registry=x["notice"],
                    travel=x["travel"],
                )
            )
    scenario(
        "G02-22 difference estimate",
        evidence,
        "Run 144 snow holds only, no lift in this packet. R144 selected histories with mesh source as sole recorded hold. Six 伊達 and one 赤井川. Methods disagree. Registry checks pending. Earlier evidence without a complete gate history earns no credit.",
    )
    f = read(inp.R146)
    held = sum(y["held"] for y in f["forest"]["towns"].values())
    ha = f["hectares"]["道有林 unresolved (municipal hold)"]
    scenario(
        "Release 道有林 hold",
        None,
        f"R146 records {held:,} held lots and {ha} ha. Missing downstream lift, return and road measurements.",
    )
    scenario(
        "Otari Onsen 公図",
        None,
        "B71 R9 terrain only. 13 matching sheets use arbitrary coordinates. Missing georeferenced parcel boundaries. Map count and cost pending lane 10.",
    )
    return out, evidence


# Immutable excerpt from the independently committed #645. Its branch is
# outside this stack. CI can check the packet without fetching another branch.
OTARI = dict(
    head="ab2e541e0b4486580a78673b77f689722f545aa6",
    sha256="470322e793181e67397de714fe704626d85707ba09a3f10277696212677e6a60",
    id="B71-R6-df704c5d2784",
    median=155.26765115165165,
    p25=154.88463928972396,
    votes=16,
    road=123.3821811632241,
    cm=262,
    length_m=308.577380894971,
    gain_m=101.00371954832622,
)


def verify_otari():
    import subprocess

    raw = subprocess.check_output(
        ["git", "show", OTARI["head"] + ":docs/snowrecon_b71_r9.json"]
    )
    assert hashlib.sha256(raw).hexdigest() == OTARI["sha256"]
    x = next(v for v in json.loads(raw)["rows"] if v["id"] == OTARI["id"])
    for src in [
        pick(x["vote"], "median", "p25", "votes"),
        pick(x["lift"], "length_m", "gain_m"),
        dict(road=x["road"]["m"], cm=x["vote"]["base"]["cm"]),
    ]:
        assert all(OTARI[k] == v for k, v in src.items())
    assert "13 of 13" in x["reason"]


def build():
    rows, geometry = packet()
    atlas_rows, snow = atlas(rows)
    shapes = {}
    for x in rows:
        x["members"] = []
        for v in geometry[x["id"]]:
            k = hashlib.sha256(sh.normalize(sh.geometry.shape(v)).wkb).hexdigest()
            shapes[k] = v
            x["members"].append(k)
        for k in [
            "access",
            "cat",
            "runout",
            "neighbours",
            "screen",
            "scenarios",
            "steep",
        ]:
            x.setdefault(k, UNKNOWN)
    fee = read(inp.R150)["pins"]["fees"]
    assert (
        fee["sha256"]
        == "f5acd1f743201abb033f8192a1ff4452a54ac3808328fe49a579338cf145c069"
    )
    return dict(
        rows={x["id"]: x for x in rows},
        order=[x["id"] for x in rows],
        shapes=shapes,
        atlas=atlas_rows,
        snow=snow,
        questions=QUESTIONS,
        otari=OTARI,
        fee=dict(
            url=fee["url"],
            sha256=fee["sha256"],
            checked="2027-01-01",
            yen=330,
            mapYen=360,
        ),
    )


if __name__ == "__main__":
    verify_otari()
    data = build()
    print([(x["name"], x["configurations"], x["sites"]) for x in data["atlas"]])
    (inp.ROOT / inp.R158).write_text(
        json.dumps(
            inp.stamped(inp.R158, data),
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    )
