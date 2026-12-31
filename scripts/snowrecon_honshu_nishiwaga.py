"""Recheck the six Tsukioka lots from the offline sweep cache. No title data."""

import csv
import datetime
import json
from pathlib import Path

import shapely as sh
import snowrecon_honshu_sweep as sweep
import snowrecon_inputs as inputs

ROOT = inputs.ROOT
OUT = "docs/snowrecon_honshu_tsukioka_actions.json"
CSV = OUT[:-4] + "csv"
SWEEP = "docs/snowrecon_honshu_sweep.json"
LOG = "scripts/snowrecon_honshu_nishiwaga_tiles.json"


def selection():
    site = sweep.read(SWEEP)["site"]
    (selected,) = [o for o in site["options"] if o["key"] == site["selected"]]
    options = [selected, *site["options"][:3]]
    lots = {str(i): site["lots"][str(i)] for o in options for i in o["lots"]}
    assert len(lots) == 6 and len({o["key"] for o in options}) == 4
    return dict(count=len(site["options"]), selected=site["selected"], options=options, lots=lots)


def screen(site):
    import osmium

    sweep.configure()
    pins = sweep.read(sweep.SOURCES)["sha256"]
    for name in ("06322.lots", "ski.json", "tohoku.pbf"):
        if sweep.sha(sweep.ROOT / name) != pins[name]:
            raise ValueError(name)
    labels, tree = sweep.g.c.lots("06322")
    lots = {i: tree.geometries[int(i)] for i in site["lots"]}
    geom = sh.union_all(list(lots.values()))
    sh.prepare(geom)
    layers = {"buildings": [], "residential": []}
    factory = osmium.geom.WKBFactory()
    stream = (
        osmium.FileProcessor(sweep.ROOT / "tohoku.pbf")
        .with_locations()
        .with_areas()
        .with_filter(osmium.filter.KeyFilter("building", "landuse"))
    )
    for f in stream:
        if f.tags.get("building") not in (None, "no"):
            kind = "buildings"
        elif f.tags.get("landuse") == "residential":
            kind = "residential"
        else:
            continue
        if f.is_area():
            g = sh.make_valid(sh.from_wkb(factory.create_multipolygon(f)))
        elif f.is_node() and kind == "buildings":
            g = sh.Point(f.location.lon, f.location.lat)
        else:
            continue
        if geom.intersects(g):
            layers[kind].append(g)
    result = {}
    for i, g in lots.items():
        orig = site["lots"][i]
        if any(orig[k] != labels[int(i)][k] for k in ("所在", "地番")):
            raise ValueError(i)
        m = sweep.core.to_metres(g, 32654)
        result[i] = dict(
            resort_fraction=sweep.rules.share(m, sweep.resorts()),
            buildings=sum(
                g.intersects(b) and (b.area == 0 or g.intersection(b).area > 0)
                for b in layers["buildings"]
            ),
            residential_m2=sweep.core.to_metres(
                g.intersection(sh.union_all(layers["residential"])), 32654
            ).area,
        )
    return result


FIELDS = ("task", "locality", "lot", "role", "office", "check", "status", "date")
STATES = {"not_sent", "sent", "answered_clear", "answered_block"}


def tasks(site):
    rows = []
    selected = site["options"][0]
    for task, office, question in (
        (
            "registry",
            "山形地方法務局",
            "登記事項証明書（全部事項） · 甲区 権利者区分のみ · 乙区 地上権 / 分収 / 地役権",
        ),
        (
            "forest",
            "山形県 村山総合支庁 森林整備課",
            "県有林・県行造林・分収林の該当有無（はい／いいえのみ）",
        ),
    ):
        for i, lot in sorted(site["lots"].items(), key=lambda pair: pair[1]["地番"]):
            role = (
                "selected base"
                if int(i) in selected["base"]
                else "natural ski-through" if int(i) in selected["lots"] else "alternative base"
            )
            rows.append((task, "西川町 " + lot["所在"], lot["地番"], role, office, question))
    evidence = sweep.read("docs/snowrecon_tsukioka.json")
    roads = evidence["winter"]["roads"]
    (way,) = [r["way"] for r in roads if r["highway"] == "residential"]
    (ref,) = [r["ref"] for r in roads if r["highway"] == "motorway"]
    options = sweep.read("docs/snowrecon_tsukioka_canopy.json")["options"]
    canopy = options[0]
    if canopy["key"] != selected["key"]:
        raise ValueError("Canopy option mismatch")
    note = (
        "canopy model closed on all four routes; visit should confirm"
        if len(options) == 4 and all(o["ski_through_canopy"] == "closed" for o in options)
        else f"canopy model: {canopy['ski_through_canopy']}"
    )
    paths = evidence["canopy"]["lines"]
    rows.extend(
        [
            (
                "town",
                "西川町 大字月岡",
                "",
                "all options",
                "西川町",
                f"Are the {ref} approach and residential way {way} plowed? Where is legal winter entry? Which 林地開発許可 thresholds apply in the regional-plan forest?",
            ),
            (
                "visit",
                "西川町 大字月岡",
                "622-1",
                "natural ski-through",
                "site visit",
                f"With permission check canopy spacing on the {paths['return']['inside_m']} m return and {paths['cat_terrain_only']['inside_m']} m climb. Locate entry and any open snowcat line requiring no clearing. {note}",
            ),
        ]
    )
    return rows


def status(site, rows):
    expected = tasks(site)
    if not rows or tuple(rows[0]) != FIELDS or len(rows) != len(expected) + 1:
        raise ValueError("Action packet schema")
    cleared = True
    for row, task in zip(rows[1:], expected):
        if len(row) != len(FIELDS) or tuple(row[:-2]) != task or row[-2] not in STATES:
            raise ValueError("Only task status and date may change")
        if datetime.date.fromisoformat(row[-1]).isoformat() != row[-1]:
            raise ValueError("Action date")
        if row[0] in ("registry", "forest") and row[-2] != "answered_clear":
            cleared = False
    # Even a complete packet requires separate human review of the remaining holds.
    return "review_required" if cleared else "hold"


def packet(site):
    with (ROOT / CSV).open(newline="", encoding="utf-8") as f:
        return status(site, list(csv.reader(f)))


def build(survey):
    site = selection()
    if set(survey) != set(site["lots"]):
        raise ValueError("six lot screen")
    for i, lot in site["lots"].items():
        check = survey[i]
        if (
            set(check) != {"resort_fraction", "buildings", "residential_m2"}
            or check["resort_fraction"] != lot["resort_fraction"]
            or check["buildings"] != lot["osm"]["count"]
            or not isinstance(check["residential_m2"], (int, float))
            or not 0 <= check["residential_m2"] < float("inf")
        ):
            raise ValueError("Rule 10 evidence changed")
    site.update(screen=survey, packet=packet(site), registry="hold", pref_forest="unverified")
    return site


def check():
    data = inputs.cached_payload(OUT)
    if data != build(data["screen"]):
        raise ValueError("Unreviewed decision data")
    continuation = sweep.read(LOG)
    budget = continuation["prior"]
    disk = budget["df_kib"]
    if (
        budget["stop"] != "deferred_disk"
        or budget["sha256"]
        or disk["decision"] + disk["shortfall"] != disk["required"]
        or disk["shortfall"] <= 0
    ):
        raise ValueError("Disk decision")
    prior = sweep.read(SWEEP)["resume"]["towns"]["03366"]
    tiles = sweep.read("docs/snowrecon_honshu_cardlots.json")["nishiwaga"]
    if (
        prior["before"] != len(tiles["rows"])
        or budget["remaining"] != prior["before"]
        or budget["next_index"] != prior["start"]
        or prior["after"] != continuation["remaining"]
        or prior["stops"] != tiles["stops"]
        or budget["additional"] != tiles["additional"]
        or budget["total"] != tiles["total"]
    ):
        raise ValueError("Deferred census")


if __name__ == "__main__":
    import sys

    if "publish" in sys.argv:
        data = build(screen(selection()))
        (ROOT / OUT).write_text(
            json.dumps(inputs.stamped(OUT, data), ensure_ascii=False, sort_keys=True, indent=2) + "\n"
        )
    check()
