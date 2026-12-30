"""Compose Plot Swipe context from pinned observations. Never modifies the registry."""

import json
import re
from datetime import date
import snowrecon_inputs as inputs

ROOT = inputs.ROOT
SWEET = "MT-4794AFC2C63919B1"
OWNERS = {"municipal", "company", "private", "national", "prefectural", "unknown"}
FIELDS = {"resort", "owner_type", "sales", "current_use", "easements", "history_note"}


def read(p):
    return json.loads((ROOT / p).read_bytes())


def encode(d):
    return (
        json.dumps(d, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")) + "\n"
    )


def validate(facts, sources):
    """Only reviewed, sourced fields may override automatic unknowns."""
    urls = {v["url"] for v in sources.values()}
    if not FIELDS - {"history_note"} <= facts.keys() <= FIELDS:
        raise ValueError("facts schema")
    for key, x in facts.items():
        if key == "sales" and isinstance(x, list):
            if not x:
                raise ValueError("No results is unknown")
            for item in x:
                if (
                    set(item) != {"kind", "year", "url", "retrieved"}
                    or item["kind"] not in ("sale", "municipal tender", "auction", "listing")
                    or item["url"] not in urls
                    or type(item["year"]) != int
                ):
                    raise ValueError(key)
                date.fromisoformat(item["retrieved"])
            continue
        if x.get("unknown") is True:
            if (
                set(x) != {"unknown", "searched"}
                or not set(x["searched"]) <= urls
                or len(set(x["searched"])) < 2
            ):
                raise ValueError("searches")
            continue
        fields = dict(
            resort={"name_en", "name_ja", "opened", "closed"},
            history_note={"text_en"},
            current_use={"value", "as_of"},
            owner_type={"value"},
            easements={"value"},
        )
        if set(x) - {"sources"} - fields[key] or not x.get("sources"):
            raise ValueError(key)
        for a in x["sources"]:
            if set(a) != {"url", "title", "kind", "retrieved"} or a["url"] not in urls:
                raise ValueError("citation")
            date.fromisoformat(a["retrieved"])
        if key == "owner_type" and x["value"] not in OWNERS:
            raise ValueError(key)
        if key == "history_note" and (len(x["text_en"]) > 140 or re.search(r"\d", x["text_en"])):
            raise ValueError(key)
        if key == "resort" and any(
            x.get(y) is not None and type(x[y]) != int for y in ("opened", "closed")
        ):
            raise ValueError(key)


def reviewed(sources):
    result = {}
    for path in inputs.STORY_FACTS:
        if not (ROOT / path).exists():
            continue
        d = read(path)
        if d["_schema"] != 1 or result.keys() & d["plots"].keys():
            raise ValueError(path)
        for pid, f in d["plots"].items():
            validate(f, sources)
            result[pid] = f
    return result


def build():
    manifest = read("scripts/snowrecon_story_sources.json")
    src = manifest["sources"]
    snapshot = read("scripts/snowrecon_story_gazetteer.json")
    wind = read("scripts/snowrecon_story_wind.json")
    src.update(wind["pins"])
    if wind["nearest"].keys() != snapshot["records"].keys():
        raise ValueError("Refresh wind station matches")
    access = read("docs/snowrecon_access.json")
    hon = read(inputs.HONSHU_ORDER)["cards"]
    decks = {r["snowrecon_id"]: r for r in read("data/snowrecon_decks.json")["cards"]}
    land = read(inputs.FOREST)
    facts = reviewed(src)
    if facts.keys() - access["plots"].keys():
        raise ValueError("stale research")
    layouts = {x["snowrecon_id"]: x for x in read("docs/snowrecon_us/owner-blocks/layouts.json")["rows"]}
    lidar = {x["snowrecon_id"] for x in read("docs/snowrecon_us/lidar-blocks-wywaut.json")["rows"]}
    evidence = {
        row["snowrecon_id"]: path[len("docs/snowrecon_us/") : -5]
        for path in inputs.STORY_US
        for row in read(path)["rows"]
    }
    book = {v["id"]: v for v in read("docs/snowrecon_candidate_book_v2.json")["groups"]}
    terrain = read("docs/snowrecon_terrain.json")
    plots = {}
    variants = {}
    for key, r in snapshot["records"].items():
        pid, _, tab = key.partition("@")
        jp = r["origin"][0] > 0
        ids = ["areas", "lifts", "registry", "plots", "gsi" if jp else "usgs"]
        record = {name: r[name] for name in ("aspect", "operating", "former", "lifts", "metric", "tab")}
        record.update(tier=1 if pid in facts else 2, sources=ids)
        station = wind["nearest"].get(key)
        weather = wind["stations"].get(station)
        if weather:
            record["wind"] = weather
            ids.extend([weather["source"], "stations" if jp else "ncei-inventory"])
        if pid in evidence:
            ids.append(evidence[pid])
        if pid in lidar:
            ids.append("lidar")
        if pid in book and not tab and r["tab"] == "top-picks":
            site = book[pid]
            assert site["road_m"] == r["metric"]["road"]
            record["candidate"] = {k: site[k] for k in (
                "lot_count", "town", "median", "relief", "natural", "needs", "snow", "miss", "cat_km"
            )}
            ids.append("bookFacts")
        if pid == SWEET:
            check = read("docs/snowrecon_us/dd-mt.json")[pid]["lines"]
            assert read("docs/snowrecon_us/sweetgrass/sweetgrass.json")["sale_status"] == "unknown"
            assert (
                "ranch entity" in check[1]
                and "partly plowed" in check[0]
                and "terms unverified" in check[3]
            )
            survey = read("docs/snowrecon_us/sweetgrass/sweetgrass.json")
            block = survey["rows"][survey["card"]["sweetGrass"]]
            assert set(block["parcels"]) == set(layouts[pid]["parcel"].split(" + "))
            assert block["vertical_m"] == layouts[pid]["vertical_m"]
            assert not any(survey["card"]["sustained_cells_touched"].values())
            record["sweet"] = dict(
                decision_year=2021, closed="2022-01",
                project=survey["sources"]["exchange"],
                vertical=block["vertical_m"],
                steepRun=block["steep_max_run_m"],
                return_m=block["return_m"],
                lots=len(block["parcels"]),
                pad_m2=float(re.search(r"([0-9.]+) m²", check[2])[1]),
                winter_km=float(re.search(r"([0-9.]+) km", check[0])[1]),
                searched=["sweet", "mt"],
            )
            ids.extend(["sweet", "mt", "exchangeReport"])
            record["tier"] = 1
        if r["tab"] in ("decisions", "decision-evidence"):
            ids.append("decision")
        if pid in facts:
            record["facts"] = facts[pid]
        if pid in land:
            record["forest"] = {k: land[pid][k] for k in ("kokuyu_pct", "hoan_pct") if k in land[pid]}
            ids.extend(["forest", "a13"])
        if pid in layouts and r["tab"] == "owner-blocks":
            ids.append("layouts")
            record["restrictions"] = {
                k: layouts[pid][k]
                for k in (
                    "sweet_restriction",
                    "state_easement_m2",
                    "land_trust_m2",
                    "exchange_m2",
                    "cat_clear",
                    "return_clear",
                    "steep_max_run_m",
                )
            }
        if pid in hon:
            row = hon[pid]
            if (row["operating_resort"] or {}).get("openskimap_id") != (
                r["operating"]["id"] if r["operating"].get("inside") else None
            ):
                raise ValueError(pid)
            record["unscored"] = row["unscored_reason"]
            record["lift_status"] = row["lift_status"]
            record["ways"] = decks.get(pid, {}).get("osm_ids", [])
            ids.append("decks")
        if pid == "HON-EDGE-01":
            record["metric"] = dict(record["metric"], tier="registry_hold", blocker="Registry hold")
        if pid == "HON-010":
            lift = decks[pid]
            assert lift["top_m"] - lift["base_m"] == r["metric"]["drop"]
            record["lift_span"] = [lift["base_m"], lift["top_m"]]
            record["terrain_relief"] = terrain[pid]["relief_m"]
            ids.append("honTerrain")
            # Facility history, never title to the footprint. See city reports pp.1 and 4–8.
            record.update(tier=1, nomugi=manifest["nomugi"])
            ids.extend(["city", "strategy", "wiki", "wd", "osm"])
        if tab:
            variants.setdefault(pid, {})[tab] = record
        else:
            plots[pid] = record
    if plots.keys() != access["plots"].keys() or {k: set(v) for k, v in variants.items()} != {
        k: set(v) for k, v in access["variants"].items()
    }:
        raise ValueError("Getting there inventory mismatch")
    return inputs.stamped(
        inputs.STORY,
        dict(schema=1, plots=plots, variants=variants, areas=snapshot["areas"], sources=src),
    )


if __name__ == "__main__":
    report = build()
    (ROOT / inputs.STORY).write_text(encode(report))
    print(len(report["plots"]), "stories", len(report["variants"]), "variant IDs")
