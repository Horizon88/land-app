"""Build data/snowrecon_winners.json from a SnowRecon checkout.

Reads data/candidates.geojson (the map pins) and keeps live ski-terrain
plots scoring 70 or more. Ruled-out, rejected, audit-failed and unresolved
plots are dropped. Flint Creek (Deer Lodge, Montana) is dropped: it scores
high on the US scale but is flagged unresolved.

The snapshot is the only input the land-app refresh needs. It stores plot
location, size and terrain metrics. It does not store owner names, owner
addresses, registry (登記) records, or liens.

Usage (from a machine that can read the private repo):

    python3 scripts/snowrecon_snapshot.py --repo /path/to/snowrecon \\
        --ref 9d9581737c49c9ecc65e6fbbe903dd4a5c8d8740

Then commit data/snowrecon_winners.json and run scripts/snowrecon_merge.py.
"""
import argparse, csv, json, math, os, re, sys
from datetime import date
from pathlib import Path
import subprocess

SCREEN_MIN = 60  # No shortlist score floor in the December V2 configuration.

LISTS = ("shortlist", "ski_resort", "old_ski_area", "protection_forest")
MIN_SCORE = 70.0

# Words that mean the plot is not a live winner.
DEAD = ("ruled out", "rejected", "unresolved")


def num(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def hav(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, h)))


def place(region):
    """'Hokkaido, Japan · town' / 'Montana, USA · county' -> country, region, locality."""
    left, _, right = (region or "").partition("·")
    left, right = left.strip(), re.sub(r"\s+", " ", right.strip())
    if ", Japan" in left:
        return "Japan", left.split(",")[0].strip(), right
    if ", USA" in left:
        return "USA", left.split(",")[0].strip(), right
    return None, None, None


def clean_name(name, town):
    name = re.split(r"[（(]", name or "")[0].strip()
    name = re.sub(r"\s+", " ", name)
    if name.isupper() and re.search(r"[A-Z]", name) and len(name) > 3:
        name = name.title()
    if name and not re.search(r"[A-Za-z]", name) and town:
        name = f"{name} ({town})"
    return name[:90] or "SnowRecon plot"


def access_m(verdict):
    """Metres to a mapped road, from the terrain sentence. None if unknown.

    The winter-access tail ("plowed road ~1.6 km") is a different distance and
    is not used here. "Road at the lot" / "road touches" is 0.
    """
    v = verdict or ""
    if re.search(r"road (?:at the lot|touches)|beside a trunk road", v, re.I):
        return 0.0
    head = re.split(r"Winter access", v, maxsplit=1, flags=re.I)[0]
    patterns = [
        r"(?:tertiary|secondary|primary|trunk|residential|unclassified|service|motorway) road (\d+(?:\.\d+)?) m\b",
        r"nearest (?:plowed-class )?OSM road(?:[^.\n]{0,80}?)(\d+(?:\.\d+)?) m\b",
        r"nearest road[^.\n]{0,90}?\((\d+(?:\.\d+)?) m\b",
        r"plowed-class road (\d+(?:\.\d+)?) m\b",
        r"(?<!cat )road (\d+(?:\.\d+)?) m\b",
    ]
    for pat in patterns:
        m = re.search(pat, head, re.I)
        if m:
            return float(m.group(1))
    m = re.search(r"nearest road[^.\n]{0,120}?\((\d+(?:\.\d+)?) m\b", v, re.I)
    if m:
        return float(m.group(1))
    return None


def snow_cm(props, verdict):
    s = num(props.get("snow_core_cm"))
    if s is not None:
        return s
    m = re.search(r"snow\s+(\d+(?:\.\d+)?)\s*cm", verdict or "", re.I)
    return float(m.group(1)) if m else None


def live(props):
    score = num(props.get("score"))
    if score is None or score < MIN_SCORE:
        return False
    if props.get("list") not in LISTS:
        return False
    floor = str(props.get("floor") or "")
    if not floor.lower().startswith("pass") or "fail" in floor.lower():
        return False
    if str(props.get("audit") or "").strip():
        return False
    blob = " ".join(
        str(props.get(k) or "")
        for k in ("region", "name", "verdict", "status", "id")
    ).lower()
    # Flint Creek scores ~88 on the US scale and is still unresolved.
    if "flint creek" in blob:
        return False
    # Iwanai Resort (SR-OG064) and the Iwanai 331 lots stay off the public deck.
    if props.get("id") == "SR-OG064" or "iwanai" in blob:
        return False
    if any(w in blob for w in DEAD):
        return False
    return True


def same_footprint(kept, row):
    """True when row is another score of ground already kept (higher score)."""
    d = hav(kept["lat"], kept["lon"], row["lat"], row["lon"])
    hk, hr = kept["area_ha"] or 0, row["area_ha"] or 0
    if d <= 0.08 and (not hk or not hr or abs(hk - hr) / max(hk, hr) <= 0.25):
        return True
    # A lot sitting inside a higher-scoring resort footprint (Iwanai 331-x).
    if (
        d <= 1.2
        and kept.get("kind") == "ski_resort"
        and row.get("kind") == "ski_resort"
        and hk
        and hr < 0.6 * hk
    ):
        return True
    return False


def build(features):
    cand = []
    for f in features:
        props = f.get("properties") or {}
        if not live(props):
            continue
        geom = (f.get("geometry") or {}).get("coordinates") or [None, None]
        lon, lat = num(geom[0]), num(geom[1])
        if lat is None or lon is None:
            continue
        country, region, locality = place(props.get("region") or "")
        if not country:
            print(f"skip {props.get('id')}: unrecognised region {props.get('region')!r}", file=sys.stderr)
            continue
        verdict = props.get("verdict") or ""
        town = (props.get("town") or "").strip()
        kind = props.get("list")
        ski_status = str(props.get("status") or "")
        if ski_status not in ("operating", "suspended", "closed", "on hiatus"):
            ski_status = ""
        winter = str(props.get("winter_class") or "").strip()
        row = {
            "id": props.get("id"),
            "name": clean_name(props.get("name"), town or locality.split(" ")[0] if locality else ""),
            "country": country,
            "region": region,
            "locality": locality[:80],
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "area_ha": num(props.get("area_ha")),
            "score": round(num(props.get("score")), 1),
            "drop_m": num(props.get("drop_m")),
            "strict_drop_m": num(props.get("strict_drop_m")),
            "core_ha": num(props.get("core_ha")),
            "access_m": access_m(verdict),
            "snow_cm": snow_cm(props, verdict),
            "winter": winter,
            "winter_demoted": bool(props.get("winter_demoted")),
            "weaker": "weaker" in str(props.get("floor") or "").lower()
            or "weaker" in str(props.get("descent_flag") or "").lower(),
            "ski_status": ski_status,
            "kind": kind,
            "status": "live",
        }
        cand.append(row)
    cand.sort(key=lambda r: (-r["score"], r["id"] or ""))
    kept = []
    for row in cand:
        prior = next((k for k in kept if same_footprint(k, row)), None)
        if prior:
            print(
                f"drop {row['id']} {row['score']} as same footprint as {prior['id']} {prior['score']}",
                file=sys.stderr,
            )
            continue
        kept.append(row)
    # Stable, score-desc order. Round metrics the description will quote.
    for r in kept:
        for k in ("drop_m", "strict_drop_m", "core_ha", "area_ha", "access_m", "snow_cm"):
            if r[k] is not None:
                r[k] = round(r[k], 1)
        if not r["winter"]:
            r.pop("winter")
        if not r["ski_status"]:
            r.pop("ski_status")
        if not r["winter_demoted"]:
            r.pop("winter_demoted")
        if not r["weaker"]:
            r.pop("weaker")
        for k in ("strict_drop_m", "core_ha", "access_m", "snow_cm", "locality"):
            if r.get(k) in (None, ""):
                r.pop(k, None)
    return kept


def load_resort_public(path):
    """English resort name and road distance only. Owner columns are ignored."""
    if not path or not os.path.exists(path):
        return {}
    out = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        out[r["id"]] = {
            "name_en": (r.get("name_en") or "").strip(),
            "road_m": num(r.get("plowed_road_m")),
            "snow_cm": num(r.get("snow_core_cm")),
        }
    return out


def enrich(plots, resort):
    for p in plots:
        extra = resort.get(p["id"])
        if not extra:
            continue
        if extra["name_en"] and not re.search(r"\b(owner|rep\.)\b", extra["name_en"], re.I):
            p["name"] = clean_name(extra["name_en"], "")
        if p.get("access_m") is None and extra["road_m"] is not None:
            p["access_m"] = round(extra["road_m"], 1)
        if p.get("snow_cm") is None and extra["snow_cm"] is not None:
            p["snow_cm"] = round(extra["snow_cm"], 1)


def screen_pool(features, winners, towns, minimum=SCREEN_MIN):
    """Copy numeric whitelist fields only. Never copy free-text source labels."""
    rows = []
    for f in features:
        p = f["properties"]
        pid, score = p.get("id"), num(p.get("score"))
        if not pid or pid in winners or score is None or not minimum <= score < MIN_SCORE:
            continue
        if place(p.get("region"))[:2] != ("Japan", "Hokkaido") or str(p.get("audit") or "").strip():
            continue
        blob = " ".join(str(p.get(k) or "") for k in ("region", "name", "verdict", "status", "id")).lower()
        if pid == "SR-OG064" or any(word in blob for word in (*DEAD, "iwanai", "岩内町")):
            continue
        if f.get("geometry") and f["geometry"]["type"] == "Point":
            lon, lat = f["geometry"]["coordinates"][:2]
            rows.append(dict(id=pid, lat=lat, lon=lon, score=score, area_ha=num(p.get("area_ha")),
                             drop_m=num(p.get("drop_m"))))
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("ambiguous candidate IDs")
    return sorted(towns(rows), key=lambda r: (-r["score"], r["id"]))


def snapshot_screen(args):
    from shapely.geometry import Point
    from snowrecon_inputs import ROOT, WINNERS, stamped
    from snowrecon_japan import screen_towns
    from snowrecon_screen import POOL, allowed, validate_pool

    if not args.repo or not re.fullmatch("[a-f0-9]{40}", args.ref) or args.candidates:
        sys.exit("--screen requires --repo and a pinned --ref")
    raw = subprocess.check_output(["git", "-C", args.repo, "show", args.ref + ":data/candidates.geojson"])
    winners = {r["id"] for r in json.loads((ROOT / WINNERS).read_bytes())["plots"]}

    def towns(rows):
        hits = screen_towns({r["id"]: (Point(r["lon"], r["lat"]), False) for r in rows})
        return [r for r in rows if allowed(hits[r["id"]][0])]

    model = os.environ.get("SNOWRECON_MODEL")
    cfg = json.loads((Path(model) / "config.json").read_bytes()) if model else {}
    minimum = cfg.get("shortlist_min", SCREEN_MIN)
    source = "score.cfg.shortlist_min" if "shortlist_min" in cfg else "fallback"
    rows = screen_pool(json.loads(raw)["features"], winners, towns, minimum)
    data = dict(source_ref=args.ref, screen_min=minimum, screen_min_source=source, plots=rows)
    validate_pool(data)
    out = Path(args.o) if args.o else ROOT / POOL
    out.write_text(json.dumps(stamped(POOL, data), indent=1, allow_nan=False) + "\n")
    print(f"{len(rows)} candidates, SCREEN_MIN={minimum} ({source})")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", help="SnowRecon checkout (reads data/candidates.geojson)")
    ap.add_argument("--candidates", help="candidates.geojson path (overrides --repo)")
    ap.add_argument("--ref", default="", help="commit SHA the geojson was read from")
    ap.add_argument(
        "--resort-csv",
        help="optional resort-ranking.csv; only the English name, snow and road distance are read",
    )
    ap.add_argument("-o")
    ap.add_argument("--screen", action="store_true")
    args = ap.parse_args()
    if args.screen:
        return snapshot_screen(args)
    args.o = args.o or os.path.join(os.path.dirname(__file__), "..", "data", "snowrecon_winners.json")
    path = args.candidates
    if not path:
        if not args.repo:
            sys.exit("pass --repo or --candidates")
        path = os.path.join(args.repo, "data", "candidates.geojson")
    fc = json.load(open(path, encoding="utf-8"))
    plots = build(fc["features"])
    enrich(plots, load_resort_public(args.resort_csv))
    doc = {
        "source_repo": "Horizon88/snowrecon",
        "source_branch": "codex/candidates-layer",
        "source_ref": args.ref,
        "built": date.today().isoformat(),
        "min_score": MIN_SCORE,
        "rule": (
            "Live SnowRecon candidates scoring >= 70 from candidates.geojson "
            "lists shortlist, ski_resort, old_ski_area and protection_forest. "
            "Floor must pass. Audit failures, ruled-out, rejected and unresolved "
            "plots are omitted. Flint Creek (Deer Lodge, Montana) is omitted as "
            "unresolved. Iwanai Resort (SR-OG064) and the Iwanai 331 lots are "
            "omitted. Pins within 80 m with a similar area collapse to the "
            "higher score, and a smaller ski-area unit inside a higher-scoring "
            "resort footprint is dropped. Location, size and terrain only."
        ),
        "plots": plots,
    }
    text = json.dumps(doc, ensure_ascii=False, indent=2)
    banned = ("登記", "根抵当", "owner", "Owner", "lien", "住所")
    for w in banned:
        if w in text:
            sys.exit(f"refusing to write snapshot: found {w!r}")
    out = os.path.abspath(args.o)
    json.dump(doc, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    open(out, "a").write("\n")
    print(f"wrote {len(plots)} plots -> {out}", file=sys.stderr)
    for r in plots:
        if r["country"] == "Japan":
            print(f"  {r['score']:5.1f}  {r['id']:16}  {r['name']}", file=sys.stderr)


if __name__ == "__main__":
    main()
