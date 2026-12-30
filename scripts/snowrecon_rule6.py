"""Offline decision comparison. No parcel searches, tier writes or outbound requests."""

import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

import snowrecon_lead_verdicts as base

ROOT = base.ROOT
PACKET = "data/snowrecon_us_rule6.json"
CARDS = base.US + "rule6.json"
PINS = {
    "main": "99998c5bfa62ec48fe9b6be29abf7c4b2d9b37c0",
    "403": "826d6ca01cc3dde7ac47e2e9ea267a09a13543b4",
    "404": "d9a0abcf7256e03aae0d89db24049becf88099b6",
    "405": "7fd11d350e9e0e9cb3f3c09e8ee9fad9853b0438",
    "406": "00babc0ef42e1c71c39a49273fedee172db75f46",
    "land": "c2c2aeb48d93c030cd6b7d96979cb0a7cfac9039",
    "395": "d475eb9c979cf1d6f9244c597c3d27ae21c8a890",
}
FIELDS = (
    "owner type",
    "deed and exchange limits",
    "conservation easements",
    "legal access",
    "winter road",
    "sale status",
)
PENDING = "pending (owned elsewhere)"
CLUB = "operating resort or private club land"
CLEAR = "no resort or club evidence"
OPEN = "lead_with_open_items"
ALIGNED = "reportable_with_stated_unknowns"
SWEET = "MT-4794AFC2C63919B1"


@lru_cache(None)
def files(lane):
    return set(base.git("ls-tree", "--name-only", "-r", PINS[lane]).decode().splitlines())


@lru_cache(None)
def read(lane, path):
    if path not in files(lane):
        return {}
    return json.loads(base.git("show", PINS[lane] + ":" + path))


def cite(lane, path):
    return f"https://github.com/Horizon88/land-app/blob/{PINS[lane]}/{path}"


def verdict(s, aligned=False):
    current = base.decide(s)[0]
    if s.get("resort") == CLUB:
        return "reject"
    if not aligned or current != OPEN:
        return current
    if s.get("shadow_only") or s.get("floor_withdrawn") or not s.get("floor_verified"):
        return OPEN
    if (
        s.get("lidar") not in ("confirmed", "confirmed_with_steep_review")
        or s.get("both_clear") is not True
    ):
        return OPEN
    if not s.get("neighbour_record") or s.get("resort") not in (CLEAR, PENDING):
        return OPEN
    if not all(
        isinstance((s.get("travel_km") or {}).get(k), (int, float))
        for k in ("strip", "public", "airline", "major", "town", "city50k", "city100k")
    ):
        return OPEN
    for field in FIELDS:
        item = s["checks"].get(field, {})
        if not item.get("checked"):
            return OPEN
        if item.get("value") in (None, "", "unknown") and not any(
            url.startswith("https://") for url in item.get("sources", [])
        ):
            return OPEN
    return ALIGNED


@lru_cache(None)
def land_results():
    # Consume only the published results of the separate screen. Preserve the
    # most restrictive result when the same ID appears in more than one tab.
    raw = base.git("show", PINS["land"] + ":docs/snowrecon_us/land-screen.js").decode()
    index = defaultdict(set)
    for uid, status in re.findall(r'\["([^"]+)", "([^"]+)", (?:false|true)\]', raw):
        index[uid].add(status)
    assert index
    return {
        k: (
            CLUB
            if CLUB in v
            else "owner not checked" if "owner not checked" in v else CLEAR if v == {CLEAR} else PENDING
        )
        for k, v in index.items()
    }


def tried(obj):
    """A cited query or result, never a bare referral or an unsent draft."""
    if isinstance(obj, list):
        return any(map(tried, obj))
    if not isinstance(obj, dict):
        return False
    if str(obj.get("url", "")).startswith(("https://", "http://")) and (
        obj.get("status") == "checked" or obj.get("http") or obj.get("query")
    ):
        return True
    return any(tried(v) for v in obj.values() if isinstance(v, (list, dict)))


def item(value, *sources):
    known = value not in (None, "", "unknown", "not_checked")
    return dict(
        value=value if known else "unknown", checked=known or bool(sources), sources=list(sources)
    )


def evidence(row):
    s = row.copy()
    uid = s["id"]
    s["resort"] = land_results().get(uid, PENDING)
    s["neighbour_record"] = s["neighbours"] not in (
        "not recorded",
        "contiguity only, individual neighbours not recorded",
        None,
    )
    s["evidence"] = [cite("395", base.OUT), cite("land", "docs/snowrecon_us/land-screen.js")]
    path = base.DD + uid + ".json"
    if path not in files("403"):
        path = base.DD + uid + ".access.json"
    dd = read("403", path)
    ddref = cite("403", path)
    titlepath = base.DD + uid + ".title.json"
    title = read("main", titlepath)
    title_ref = cite("main", titlepath)
    titles = title.get("title_history", {}).get("lots", [])
    supplement = read("405", "data/snowrecon_us_benewah_title.json")
    if uid in supplement["sites"] and sorted(supplement["sites"][uid]) == sorted(s["lots"]):
        titles = [supplement["lots"][k]["title_history"] for k in supplement["sites"][uid]]
        title_ref = cite("405", "data/snowrecon_us_benewah_title.json")
    if titles:
        assert sorted(x["lot"] for x in titles) == sorted(s["lots"])
    legal = dd.get("legal_access", {})
    winter = dd.get("winter_road_evidence", {})
    s.update(legal=legal.get("status", s["legal"]), winter=winter.get("status", s["winter"]))
    limits = []
    if tried(dd.get("land_exchange_or_deed_limits")):
        limits.append(ddref)
    if titles and all(
        any(
            tried(x.get(k)) for k in ("patents", "section_searches", "trust", "usfs_decisions", "deeds")
        )
        for x in titles
    ):
        limits.append(title_ref)
    listing = title.get("listing_match", {})
    sale = []
    if (
        listing.get("checked_on")
        and listing.get("sources")
        and listing.get("result") not in ("unknown", "not_checked", None)
    ):
        sale = [cite("main", titlepath), cite("main", listing["sources"])]
    elif tried(dd.get("sale_status")):
        sale = [ddref]
    checks = {
        "owner type": item(s["owner_type"], *([ddref] if tried(dd.get("owner_type")) else [])),
        "legal access": item(
            s["legal"] if s["legal"] in base.LEGAL else None, *([ddref] if tried(legal) else [])
        ),
        "winter road": item(s["winter"], *([ddref] if tried(winter) else [])),
        "deed and exchange limits": item("checked" if s["title_checked"] else None, *limits),
        "conservation easements": item(
            "zero mapped overlap" if s["easement_pct"] == 0 else None,
            *([ddref] if tried(dd.get("easements")) else []),
        ),
        "sale status": item(s["sale_status"], *sale),
    }
    s["checks"] = checks
    path = base.DD + uid + ".neighbours.json"
    extra = read("406", path).get("neighbour_evidence")
    if extra:
        assert sorted(extra["table"]) == sorted(s["lots"])
        s["neighbour_record"] = bool(extra["table"])
        s["evidence"].append(cite("406", path))
        source = "data/snowrecon_us_neighbour_evidence/layouts.json"
        m = read("406", source)["+".join(sorted(s["lots"]))]["fits"][str(s["snow"]["floor_m"])]
        if m["status"] == "measured" and not s["shadow_only"]:
            s["evidence"].append(cite("406", source))
            s["both_clear"] = m["cat_clear"] and m["return_clear"]
            s["comparison_return_m"] = m["return_m"]
            # Never promote from an experimental rerun. Surface conflicting measurements.
            if m["assessment"] in ("discretion", "fail"):
                s["lidar"] = "window_sensitive"
                s["shortfall"] = m.get("shortfall")
    sweet = read("404", base.DD + "sweet-grass-close.json").get(uid)
    if sweet:
        assert sorted(sweet["lots"]) == sorted(s["lots"])
        s["evidence"].append(cite("404", base.DD + "sweet-grass-close.json"))
        if (
            sweet["neighbors"]["status"] == "checked"
            and sweet["neighbors"]["scope"] == "benchmark"
            and uid == SWEET
        ):
            s["neighbour_record"] = True
        if sweet["owner_type"] != "unknown":
            checks["owner type"] = item(sweet["owner_type"])
    if uid == SWEET:
        path = base.US + "sweetgrass/close.json"
        sg = read("404", path)
        ref = cite("404", path)
        assert sg["benchmark"] == uid
        s["evidence"].append(ref)
        s.update(
            legal=sg["route"]["legal"],
            winter=sg["route"]["winter"],
            easement_pct=sg["easements"]["easement_pct"],
        )
        checks["legal access"] = item(s["legal"] if s["legal"] in base.LEGAL else None, ref)
        checks["winter road"] = item(s["winter"], ref)
        checks["conservation easements"] = item(None, ref)
        checks["deed and exchange limits"] = item(None, ref)
    b = read("405", "data/snowrecon_us_benewah_lidar.json")
    if uid == b["id"]:
        assert sorted(s["lots"]) == sorted(b["lots"])
        s.update(
            lidar=b["lidar_class"], return_m=b["metrics"]["return_m"], shortfall=b["check"]["shortfall"]
        )
        s["evidence"].append(cite("405", "data/snowrecon_us_benewah_lidar.json"))
    # Known values can come directly from the frozen verdict inputs.
    for field in checks.values():
        if field["checked"] and not field["sources"] and field["value"] != "unknown":
            field["sources"] = [cite("395", base.OUT)]
    if sweet and sweet["owner_type"] != "unknown":
        checks["owner type"]["sources"] = [cite("404", base.DD + "sweet-grass-close.json")]
    return s


def report(s):
    unknown = [k for k, v in s["checks"].items() if v["value"] == "unknown"]
    missing = [k for k, v in s["checks"].items() if not v["checked"]]
    if s["resort"] != CLEAR and s["resort"] != CLUB:
        unknown.append("resort/club")
    if not s["neighbour_record"]:
        missing.append("neighbour evidence")
    if not s["floor_verified"]:
        missing.append("verified R0")
    if s["lidar"] not in ("confirmed", "confirmed_with_steep_review"):
        missing.append(s["lidar"].replace("_", " "))
    elif not s["both_clear"]:
        missing.append("both routes clear")
    if not s.get("travel_km"):
        missing.append("Getting there")
    if s["resort"] not in (PENDING, CLEAR, CLUB):
        missing.append("resort/club check")
    if s["shadow_only"]:
        missing.append("shadow only")
    return dict(
        **{
            k: s[k]
            for k in (
                "id",
                "county",
                "state",
                "lots",
                "checks",
                "evidence",
                "resort",
                "legal",
                "winter",
                "lidar",
                "neighbour_record",
                "floor_verified",
                "both_clear",
                "travel_km",
                "easement_pct",
                "return_m",
            )
        },
        comparison_return_m=s.get("comparison_return_m"),
        shortfall=s.get("shortfall"),
        current=verdict(s),
        aligned=verdict(s, True),
        unknown=unknown,
        missing=missing,
    )


def detail(r):
    info = []
    if r["resort"] == CLUB:
        info.append("Excluded under Rule 10 · operating resort or private club land")
    elif r["resort"] == PENDING:
        info.append("Resort/club review pending (owned elsewhere)")
    if r["unknown"]:
        info.append("Unknown: " + ", ".join(r["unknown"]))
    if r["missing"]:
        info.append("Still open: " + ", ".join(r["missing"]))
    if r["legal"] == "depends_on_unverified_row":
        info.append("Right of way unverified")
    if r["legal"] == "no_public_access_found":
        info.append("No public access found")
    if r["winter"] == "seasonal_closure":
        info.append("Seasonal closure")
    if r["easement_pct"]:
        info.append(f"Mapped easement overlap {r['easement_pct']}%")
    if r["comparison_return_m"] is not None and r["comparison_return_m"] != r["return_m"]:
        info.append(f"Comparison return {r['comparison_return_m']} m, prior {r['return_m']} m")
    if r["shortfall"]:
        s = r["shortfall"]
        info.append(
            f"{s['gate']} {s['value']} m, {-s['margin']} m below {s['threshold']} m · discretion only"
        )
    return " · ".join(info)


def table(rows, mode):
    title = "Current verdicts" if mode == "current" else "Rule 6 comparison · inactive"
    counts = Counter(r[mode] for r in rows)
    lines = [
        "# " + title,
        "",
        " · ".join(f"{v} {k.replace('_',' ')}" for k, v in sorted(counts.items())),
        "",
        "Rows include variants. No new passes or permissions. An attempted public check may still leave an unknown. The comparison requires verified R0, lidar and both routes, neighbour evidence, travel and all six checks. Resort or club land is excluded in both tables.",
        "",
        "[Current](rule6-current.md) · [Comparison](rule6-aligned.md) · [Checks and source links](../../data/snowrecon_us_rule6.json)",
        "",
        "| Site | County | Verdict | Unknowns and limits |",
        "|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda r: (r["id"] != SWEET, r[mode] != ALIGNED, r["id"])):
        lines.append(
            f"| {r['id']} | {r['county']}, {r['state']} | {r[mode].replace('_',' ')} | {detail(r)} |"
        )
    return "\n".join(lines) + "\n"


def render(rows):
    def encode(x):
        return json.dumps(x, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n"

    cards = {r["id"]: dict(current=r["current"], aligned=r["aligned"], detail=detail(r)) for r in rows}
    return {
        PACKET: encode(dict(inputs=PINS, sites=rows)),
        CARDS: encode(cards),
        **{base.US + "rule6-" + mode + ".md": table(rows, mode) for mode in ("current", "aligned")},
    }


def build():
    return [report(evidence(s)) for s in read("395", base.OUT)["sites"]]


if __name__ == "__main__":
    rows = build()
    for path, text in render(rows).items():
        (ROOT / path).write_text(text)
    for mode in ("current", "aligned"):
        print(mode, Counter(r[mode] for r in rows))
