"""Replace src:snowrecon rows in docs/listings.json from the committed snapshot.

A re-run deletes the previous SnowRecon rows and writes the current snapshot.
Every other listing is copied byte for byte, so a refresh cannot reshuffle or
rewrite the rest of the inventory.

    python3 scripts/snowrecon_merge.py
    python3 scripts/clean_listings.py   # snowrecon rows are exempt from the no-price drop

The snapshot (data/snowrecon_winners.json) is the input. Refreshing it from
the private SnowRecon repo is documented in docs/AI_HANDOFF.md.
North-of-44 and multi-parcel cards come from data/snowrecon_decks.json and
are rewritten on every run, with the same checks as the snapshot rows.
"""
import hashlib, json, os, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LISTINGS = os.path.join(ROOT, "docs", "listings.json")
SNAPSHOT = os.path.join(ROOT, "data", "snowrecon_winners.json")
DECKS_PATH = os.path.join(ROOT, "data", "snowrecon_decks.json")
CONTEXT_PATH = os.path.join(ROOT, "data", "snowrecon_context.json")
FOREST_PATH = os.path.join(ROOT, "data", "snowrecon_forest.json")
# Japan stays on the default deck. US rows keep their data, but a different
# tag, so a daily re-merge cannot put Montana back on #snowrecon.
SRC = "src:snowrecon"
SRC_US = "src:snowrecon-us"
MIN_SCORE = 70.0

_CC = {"Japan": "JP", "USA": "US"}
_B32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
CONTEXT = {}
if os.path.isfile(CONTEXT_PATH):
    CONTEXT = json.load(open(CONTEXT_PATH, encoding="utf-8"))
FOREST = {}
if os.path.isfile(FOREST_PATH):
    FOREST = json.load(open(FOREST_PATH, encoding="utf-8"))


def plot_code(url, cf):
    """Same stable code clean_listings.py assigns, so a later clean does not churn it."""
    n = int(hashlib.blake2b((url or "").encode(), digest_size=8).hexdigest(), 16)
    s = ""
    for _ in range(6):
        s = _B32[n % 32] + s
        n //= 32
    return f"{_CC.get(cf, 'XX')}-{s}"


def maps_url(lat, lon, pid):
    return f"https://www.google.com/maps?q={lat:.5f},{lon:.5f}#{pid}"


def describe(p):
    bits = [f"SnowRecon {p['score']}/100"]
    if p.get("drop_m") is not None:
        d = f"{_n(p['drop_m'])} m drop"
        if p.get("strict_drop_m") is not None:
            d += f" ({_n(p['strict_drop_m'])} m strict)"
        bits.append(d)
    east = p.get("east_ha")
    north = p.get("north_ha")
    mainly_east = (
        east is not None
        and north is not None
        and float(east) > float(north)
    )
    if mainly_east:
        bits.append(f"east-facing core {_n(east)} ha")
    elif p.get("core_ha") is not None:
        bits.append(f"{_n(p['core_ha'])} ha core")
    if p.get("area_ha") is not None:
        bits.append(f"{_n(p['area_ha'])} ha")
    if p.get("access_m") is not None:
        bits.append(f"road {_n(p['access_m'])} m")
    if p.get("osm_road_m") is not None and p.get("osm_road_class"):
        kind = p["osm_road_class"]
        label = "track" if kind == "track" else f"{kind} road"
        bits.append(f"nearest {label} {int(round(float(p['osm_road_m'])))} m")
    if p.get("ski_name") and p.get("ski_km") is not None:
        ski = f"nearest ski {p['ski_name']} {_n(p['ski_km'])} km"
        if p.get("ski_drive_km") is not None:
            ski += f", drive {int(round(float(p['ski_drive_km'])))} km"
            if p.get("ski_drive_min") is not None:
                ski += f" / {int(round(float(p['ski_drive_min'])))} min"
        bits.append(ski)
    if p.get("snow_cm") is not None:
        bits.append(f"snow {_n(p['snow_cm'])} cm")
    if p.get("winter"):
        bits.append("winter access: " + p["winter"])
    if p.get("winter_demoted"):
        bits.append("nearest road not plowed in winter")
    if p.get("weaker"):
        drop = p.get("drop_m")
        if drop is not None and float(drop) < 250:
            bits.append("under 250 m vertical (weaker pass)")
        else:
            bits.append("weaker pass")
    if p.get("ski_status"):
        bits.append("ski area " + p["ski_status"])
    if p.get("kind") == "protection_forest":
        bits.append("protection-forest openness screen passed")
    if p.get("hoan_pct") is not None and p.get("kokuyu_pct") is not None:
        forest = f"Forest: 保安林 {int(round(float(p['hoan_pct'])))}% · 国有林 {int(round(float(p['kokuyu_pct'])))}%"
        if p.get("kokuyu_above"):
            forest += f" · national forest above (+{int(round(float(p.get('kokuyu_above_ha') or 0)))} ha)"
        elif p.get("kokuyu_touch"):
            forest += " · national forest touches"
        else:
            forest += " · national forest above no"
        bits.append(forest)
    return " · ".join(bits)


def _n(v):
    v = float(v)
    return str(int(v)) if v == int(v) else str(round(v, 1))


def row_from(p, url):
    ha = p.get("area_ha")
    m2 = int(round(ha * 10000)) if ha else None
    ac = round(m2 / 4046.86, 3) if m2 else None
    # The table and the Triage heading show `a`, so this is the plot name
    # (the town is already in the description and, for the US, in `rg`).
    label = p["name"]
    if p["country"] == "USA" and label.startswith(p["region"] + " "):
        label = label[len(p["region"]) + 1 :]
    image = (p.get("image") or "").strip()
    # Close, wide, and regional aerials, then the slope map. Same-origin files.
    imgs = [image] if image else []
    ctx = CONTEXT.get(p["id"]) or {}
    for key in ("osm_road_m", "osm_road_class", "ski_name", "ski_km", "ski_drive_km", "ski_drive_min"):
        if ctx.get(key) is not None:
            p[key] = ctx[key]
    for key in ("hoan_pct", "kokuyu_pct", "kokuyu_touch", "kokuyu_above", "kokuyu_above_ha"):
        if (FOREST.get(p["id"]) or {}).get(key) is not None:
            p[key] = FOREST[p["id"]][key]
    for kind in ("near", "far", "region", "slope"):
        rel = f"img/snowrecon/{p['id']}-{kind}.jpg"
        if os.path.isfile(os.path.join(ROOT, "docs", rel)):
            imgs.append(rel)
    row = {
        "tp": "land",
        "cf": p["country"],
        "rg": p["region"],
        "a": label[:40],
        "name": p["name"],
        "ac": ac,
        "m2": m2,
        "lat": round(float(p["lat"]), 5),
        "lon": round(float(p["lon"]), 5),
        "r": round(float(p["score"]), 1),
        "rb": SRC_US if p.get("country") == "USA" else SRC,
        "u": url,
        "v": "mountain",
        "t": "Terrain candidate (no ask)",
        "desc": describe(p),
        "imgs": imgs,
        "alpine": True,
        "foreign_friction": 0,
        "code": plot_code(url, p["country"]),
        "snowrecon_id": p["id"],
    }
    if p.get("kind") in ("ski_resort", "old_ski_area"):
        row["ski_km"] = 0
        row["ski_r"] = p["name"]
    # No price fields. An ask is not known for these terrain candidates.
    return {k: v for k, v in row.items() if v is not None and v != ""}


def winners(doc):
    plots = doc.get("plots") or []
    out, seen = [], set()
    for p in plots:
        if (p.get("status") or "").lower() != "live":
            print(f"skip {p.get('id')}: status {p.get('status')!r}", file=sys.stderr)
            continue
        try:
            score = float(p["score"])
        except (KeyError, TypeError, ValueError):
            print(f"skip {p.get('id')}: no score", file=sys.stderr)
            continue
        # A weaker plot can sit under the usual 70 floor. Shintoku 60-1
        # (W7-02) is the 11 Dec case: rescore 68.3, still marked weaker.
        if score < MIN_SCORE and not p.get("weaker"):
            print(f"skip {p.get('id')}: score {score} < {MIN_SCORE}", file=sys.stderr)
            continue
        if p.get("country") not in ("Japan", "USA") or not p.get("region"):
            print(f"skip {p.get('id')}: missing country/region", file=sys.stderr)
            continue
        url = maps_url(float(p["lat"]), float(p["lon"]), p["id"])
        if url in seen:
            print(f"skip {p.get('id')}: duplicate url", file=sys.stderr)
            continue
        seen.add(url)
        out.append(row_from(p, url))
    return out


def raw_objects(text):
    dec = json.JSONDecoder()
    i = 0
    n = len(text)
    while i < n and text[i] in " \n\t":
        i += 1
    if i >= n or text[i] != "[":
        sys.exit("listings.json is not a JSON array")
    i += 1
    objs = []
    while True:
        while i < n and text[i] in " \n\t,":
            i += 1
        if i >= n or text[i] == "]":
            break
        obj, end = dec.raw_decode(text, i)
        objs.append((text[i:end], obj))
        i = end
    return objs


def is_snow(obj):
    return (obj.get("rb") or "").startswith("src:snowrecon")


def load_decks():
    """North-of-44 and multi-parcel cards. Same guards as the snapshot rows."""
    if not os.path.isfile(DECKS_PATH):
        return []
    doc = json.load(open(DECKS_PATH, encoding="utf-8"))
    cards = doc.get("cards") if isinstance(doc, dict) else doc
    if not isinstance(cards, list):
        sys.exit("snowrecon_decks.json has no cards list")
    rows = []
    for raw in cards:
        row = dict(raw)
        row.pop("decks", None)
        rows.append(row)
    blob = json.dumps(rows, ensure_ascii=False)
    for banned in ("登記", "根抵当", "owner", "Owner", "lien", "所有者"):
        if banned in blob:
            sys.exit(f"refusing deck rows: output contains {banned!r}")
    seen = set()
    for r in rows:
        pid = r.get("snowrecon_id") or "?"
        if r.get("usd") is not None or r.get("upm") is not None or r.get("lp") is not None:
            sys.exit(f"refusing deck row: {pid} has a price")
        if r.get("rb") != SRC:
            sys.exit(f"refusing deck row: {pid} must use {SRC}")
        if r.get("deck") not in ("north44", "multiparcel"):
            sys.exit(f"refusing deck row: {pid} has deck {r.get('deck')!r}")
        if r.get("cf") != "Japan":
            sys.exit(f"refusing deck row: {pid} is not a Japan card")
        if not pid or pid in seen:
            sys.exit(f"refusing deck row: duplicate or missing id {pid}")
        seen.add(pid)
        for rel in r.get("imgs") or []:
            if not os.path.isfile(os.path.join(ROOT, "docs", rel)):
                sys.exit(f"refusing deck row: {pid} missing {rel}")
    rows.sort(key=lambda r: (0 if r["deck"] == "north44" else 1, r.get("deck_rank") or 0))
    return rows


def main():
    doc = json.load(open(SNAPSHOT, encoding="utf-8"))
    rows = winners(doc)
    if not rows:
        sys.exit("no SnowRecon winners to merge")
    blob = json.dumps(rows, ensure_ascii=False)
    for banned in ("登記", "根抵当", "owner", "Owner", "lien"):
        if banned in blob:
            sys.exit(f"refusing to merge: output contains {banned!r}")
    for r in rows:
        if "usd" in r or "upm" in r or "lp" in r:
            sys.exit(f"refusing to merge: {r['snowrecon_id']} has a price")
    japan = [r for r in rows if r["cf"] == "Japan"]
    usa = [r for r in rows if r["cf"] == "USA"]
    if not japan:
        sys.exit("the default SnowRecon deck has no Japan rows")
    if any(r["rb"] != SRC for r in japan):
        sys.exit("Japan rows must stay on the default SnowRecon deck")
    if any(r["rb"] != SRC_US for r in usa):
        sys.exit("US rows must not use the default SnowRecon tag")
    decks = load_decks()
    ids = {r.get("snowrecon_id") for r in rows}
    for r in decks:
        if r["snowrecon_id"] in ids:
            sys.exit(f"deck id collides with the snapshot: {r['snowrecon_id']}")
    rows.extend(decks)

    text = open(LISTINGS, encoding="utf-8").read()
    objs = raw_objects(text)
    kept = [(raw, obj) for raw, obj in objs if not is_snow(obj)]
    removed = len(objs) - len(kept)
    parts = ["["]
    for i, (raw, _) in enumerate(kept):
        if i:
            parts.append(",")
        parts.append(raw)
    for r in rows:
        parts.append(",")
        parts.append(json.dumps(r, ensure_ascii=False, separators=(",", ":")))
    parts.append("]")
    new = "".join(parts)
    # The previous non-snowrecon objects must survive unchanged.
    rebuilt_old = "[" + ",".join(raw for raw, _ in kept) + "]"
    old_only = "[" + ",".join(raw for raw, obj in objs if not is_snow(obj)) + "]"
    if rebuilt_old != old_only:
        sys.exit("internal error: existing listings were not preserved")
    open(LISTINGS, "w", encoding="utf-8").write(new)
    print(
        f"snowrecon: removed {removed}, wrote {len(rows)}, total {len(kept) + len(rows)}",
        file=sys.stderr,
    )
    for r in rows:
        print(f"  {r['r']:5.1f}  {r['cf']:6}  {r['snowrecon_id']:16}  {r['name']}", file=sys.stderr)


if __name__ == "__main__":
    main()
