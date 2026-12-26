"""Nearest public road, nearest ski area, and a regional aerial for each card.

Roads are OpenStreetMap highways that the public can drive. A track is used
only when it is closer than those roads, and it is labelled as a track.
Ski areas are OSM winter-sports sites, piste sites, and lift stations, with
a short public list used only when OSM has nothing nearby. Driving figures
come from the public OSRM router. The regional frame is about 20 km across:
GSI aerial photos in Japan, NAIP in Montana.

    python3 scripts/snowrecon_context.py
    python3 scripts/snowrecon_merge.py
"""
import json, math, os, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, box
from shapely.ops import nearest_points, transform, unary_union

from snowrecon_aerial import OUT_DIR, SNAPSHOT, bbox, gsi_frame, naip_frame, save_jpeg
from snowrecon_inputs import stamped
from snowrecon_outlines import draw_geom, load_outlines, project

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CONTEXT = os.path.join(ROOT, "data", "snowrecon_context.json")
CACHE = "/tmp/sr-context"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
UA = "land-app snowrecon context"
OVERPASS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
ROAD_RE = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|track"
ROADS = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential"}
BLOCKED = {"private", "no", "customers", "permit", "restricted"}
MAGENTA = (255, 0, 186)
HALO = (0, 0, 0)
REGION_KM = (20.0, 12.5)

# Public ski areas used only when OSM has nothing within 120 km.
FALLBACK = {
    "Hokkaido": [
        ("Niseko United", 42.863, 140.687),
        ("Rusutsu Resort", 42.748, 140.896),
        ("Kiroro", 43.073, 140.993),
        ("Furano", 43.333, 142.353),
        ("Hoshino Resorts Tomamu", 43.063, 142.632),
        ("Sahoro", 43.174, 142.792),
        ("Asahidake", 43.646, 142.800),
        ("Sapporo Teine", 43.083, 141.206),
        ("Sapporo Kokusai", 43.070, 141.083),
        ("Sapporo Bankei", 43.037, 141.292),
        ("Moiwa", 43.010, 141.270),
        ("Kamui Ski Links", 43.752, 142.365),
        ("Kamoidake", 43.155, 140.980),
    ],
    "Iwate": [
        ("Appi Kogen", 39.993, 140.971),
        ("Hachimantai Resort", 39.958, 140.848),
        ("Amihari Onsen", 39.848, 140.905),
        ("Geto Kogen", 39.218, 140.855),
    ],
    "Montana": [
        ("Big Sky", 45.284, -111.401),
        ("Bridger Bowl", 45.817, -110.897),
        ("Whitefish Mountain", 48.481, -114.353),
        ("Discovery", 46.249, -113.241),
        ("Lost Trail", 45.692, -113.952),
        ("Red Lodge Mountain", 45.191, -109.336),
        ("Showdown", 46.838, -110.711),
        ("Great Divide", 46.753, -112.315),
        ("Blacktail Mountain", 48.016, -114.365),
        ("Lookout Pass", 47.456, -115.697),
        ("Montana Snowbowl", 47.023, -113.996),
        ("Maverick Mountain", 45.421, -113.128),
    ],
}


def post(url, data, timeout=90):
    body = urllib.parse.urlencode({"data": data}).encode()
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def overpass(query, timeout=90):
    last = None
    for ep in OVERPASS:
        for _ in range(3):
            try:
                return post(ep, query, timeout=timeout)
            except Exception as e:
                last = e
                time.sleep(1.5)
    raise last


def to_metres(geom, lat0, lon0):
    cos = math.cos(math.radians(lat0))
    return transform(
        lambda x, y, z=None: ((x - lon0) * 111320.0 * cos, (y - lat0) * 110540.0),
        geom,
    )


def closed(tags):
    if not tags:
        return True
    if tags.get("abandoned") == "yes" or tags.get("disused") == "yes":
        return True
    if str(tags.get("operational_status") or "") in ("closed", "abandoned"):
        return True
    return any(k.startswith("disused:") or k.startswith("abandoned:") for k in tags)


def ski_name(tags):
    return (tags.get("name:en") or tags.get("name") or "").strip()


def element_point(el):
    if "lat" in el and "lon" in el:
        return float(el["lat"]), float(el["lon"])
    c = el.get("center") or {}
    if "lat" in c and "lon" in c:
        return float(c["lat"]), float(c["lon"])
    return None


def fetch_ski(region, south, west, north, east):
    cache = os.path.join(CACHE, f"ski-{region}.json")
    if os.path.isfile(cache):
        return json.load(open(cache, encoding="utf-8"))
    q = f"""
[out:json][timeout:120];
(
  nwr["landuse"="winter_sports"]({south},{west},{north},{east});
  nwr["site"="piste"]({south},{west},{north},{east});
  nwr["leisure"="ski_resort"]({south},{west},{north},{east});
  node["aerialway"="station"]["name"]({south},{west},{north},{east});
);
out center tags;
"""
    data = overpass(q, timeout=150)
    rows = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if closed(tags):
            continue
        name = ski_name(tags)
        if not name:
            continue
        pt = element_point(el)
        if not pt:
            continue
        kind = "resort"
        if tags.get("aerialway") and tags.get("landuse") != "winter_sports" and tags.get("site") != "piste":
            kind = "lift"
        rows.append({"name": name, "lat": pt[0], "lon": pt[1], "kind": kind})
    os.makedirs(CACHE, exist_ok=True)
    json.dump(rows, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
    print(f"ski {region} {len(rows)}", flush=True)
    return rows


def hav_km(a, b):
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = math.radians(b[0] - a[0]), math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, h)))


def ski_ok(name):
    n = name.lower()
    if any(s in n for s in ("biathlon", "boundaries", "boundary", "parking")):
        return False
    # A bare town name is the municipality, not a ski area.
    if n.endswith(" town") and "ski" not in n:
        return False
    return True


def nearest_ski(plot, osm_rows):
    resorts = [r for r in osm_rows if r["kind"] == "resort" and ski_ok(r["name"])]
    lifts = [r for r in osm_rows if r["kind"] == "lift"]
    pool = list(resorts)
    for lift in lifts:
        near = min((hav_km((lift["lat"], lift["lon"]), (r["lat"], r["lon"])) for r in resorts), default=99)
        if near > 3 and ski_ok(lift["name"]):
            pool.append(lift)
    best = None
    for r in pool:
        d = hav_km((plot["lat"], plot["lon"]), (r["lat"], r["lon"]))
        if best is None or d < best[0]:
            best = (d, r["name"], r["lat"], r["lon"])
    for name, lat, lon in FALLBACK.get(plot["region"], []):
        d = hav_km((plot["lat"], plot["lon"]), (lat, lon))
        if best is None or d + 0.01 < best[0]:
            # Fallback only fills a gap. A nearer OSM hit stays.
            if best is None or best[0] > 120:
                best = (d, name, lat, lon)
    if best is None or best[0] > 160:
        return None
    return {"ski_name": best[1][:48], "ski_km": round(best[0], 1), "ski_lat": best[2], "ski_lon": best[3]}


def road_ok(tags):
    hw = tags.get("highway")
    if hw not in ROADS and hw != "track":
        return False
    access = (tags.get("access") or tags.get("motor_vehicle") or "").lower()
    if access in BLOCKED:
        return False
    if hw == "track" and access in ("forestry", "agricultural", "delivery"):
        return False
    return True


def fetch_roads(plot):
    cache = os.path.join(CACHE, "roads", f"{plot['id']}.json")
    if os.path.isfile(cache):
        return json.load(open(cache, encoding="utf-8"))
    lat, lon = plot["lat"], plot["lon"]
    elements = []
    for radius in (5000, 12000):
        q = f'[out:json][timeout:40];way["highway"~"^({ROAD_RE})$"](around:{radius},{lat},{lon});out geom;'
        try:
            data = overpass(q, timeout=50)
        except Exception as e:
            print(f"road {plot['id']} {e}", flush=True)
            data = {"elements": []}
        elements = [el for el in data.get("elements") or [] if road_ok(el.get("tags") or {})]
        if elements:
            break
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    json.dump(elements, open(cache, "w"), ensure_ascii=False)
    return elements


def line_of(el):
    pts = [(p["lon"], p["lat"]) for p in el.get("geometry") or [] if "lon" in p and "lat" in p]
    if len(pts) < 2:
        return None
    return LineString(pts)


def same_road(a, b):
    if a.get("highway") != b.get("highway"):
        return False
    if a.get("ref") and b.get("ref"):
        return a.get("ref") == b.get("ref")
    if a.get("name") and b.get("name"):
        return a.get("name") == b.get("name")
    return not a.get("name") and not b.get("name") and not a.get("ref") and not b.get("ref")


def stretch(chosen, elements, road_pt, lat):
    """A few kilometres of the same road, so the line is visible on a wide frame."""
    pool = [el for el in elements if el.get("geometry") and same_road(el.get("tags") or {}, chosen.get("tags") or {})]
    if chosen not in pool:
        pool.append(chosen)

    def ends(el):
        g = el["geometry"]
        return ((round(g[0]["lon"], 5), round(g[0]["lat"], 5)), (round(g[-1]["lon"], 5), round(g[-1]["lat"], 5)))

    adj = {}
    for el in pool:
        for end in ends(el):
            adj.setdefault(end, []).append(el)
    cos = math.cos(math.radians(lat))

    def close(el):
        for p in el["geometry"]:
            dx = (p["lon"] - road_pt[0]) * 111320.0 * cos
            dy = (p["lat"] - road_pt[1]) * 110540.0
            if dx * dx + dy * dy < 6000.0 * 6000.0:
                return True
        return False

    seen, keep, stack = set(), [], [chosen]
    while stack:
        el = stack.pop()
        key = id(el)
        if key in seen:
            continue
        seen.add(key)
        if el is not chosen and not close(el):
            continue
        keep.append(el)
        for end in ends(el):
            stack.extend(adj.get(end, []))
    lines = [line_of(el) for el in keep]
    lines = [ln for ln in lines if ln is not None]
    return unary_union(lines) if lines else line_of(chosen)


def pack_lines(geom):
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        parts = [geom]
    elif geom.geom_type == "MultiLineString":
        parts = list(geom.geoms)
    else:
        parts = [g for g in getattr(geom, "geoms", []) if g.geom_type == "LineString"]
    out = []
    for part in parts:
        simple = part.simplify(0.00008, preserve_topology=True)
        pts = [[round(x, 5), round(y, 5)] for x, y in simple.coords]
        if len(pts) >= 2:
            out.append(pts)
    return out


def nearest_road(plot, elements, lot):
    lat, lon = float(plot["lat"]), float(plot["lon"])
    target = lot if lot is not None and not lot.is_empty else Point(lon, lat)
    if target.geom_type in ("Polygon", "MultiPolygon"):
        target = target.boundary
    best = {"road": None, "track": None}
    chosen_el = {"road": None, "track": None}
    for el in elements:
        line = line_of(el)
        if line is None:
            continue
        hw = el["tags"]["highway"]
        dist = to_metres(target, lat, lon).distance(to_metres(line, lat, lon))
        slot = "track" if hw == "track" else "road"
        cur = best[slot]
        if cur is None or dist < cur[0]:
            a, b = nearest_points(target, line)
            best[slot] = (dist, hw, (a.x, a.y), (b.x, b.y))
            chosen_el[slot] = el
    road, track = best["road"], best["track"]
    if road and (track is None or road[0] <= track[0]):
        slot = "road"
    elif track:
        slot = "track"
    else:
        return None
    dist, hw, lot_pt, road_pt = best[slot]
    drawn = stretch(chosen_el[slot], elements, road_pt, lat)
    return {
        "osm_road_m": int(round(dist)),
        "osm_road_class": hw,
        "road": pack_lines(drawn),
        "lot_pt": [round(lot_pt[0], 5), round(lot_pt[1], 5)],
        "road_pt": [round(road_pt[0], 5), round(road_pt[1], 5)],
    }


def drive(plot, ski):
    url = (
        "https://router.project-osrm.org/route/v1/driving/"
        f"{plot['lon']},{plot['lat']};{ski['ski_lon']},{ski['ski_lat']}?overview=false"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=25) as r:
            data = json.load(r)
        route = (data.get("routes") or [None])[0]
        if not route:
            return {}
        return {
            "ski_drive_km": round(route["distance"] / 1000.0, 1),
            "ski_drive_min": int(round(route["duration"] / 60.0)),
        }
    except Exception:
        return {}


def xy(lon, lat, bounds, merc, w, h):
    fx, fy = project(lon, lat, bounds, merc)
    return fx * w, fy * h


def draw_line(draw, pts, width, dashed=False):
    if len(pts) < 2:
        return
    halo = width + 4
    if not dashed:
        draw.line(pts, fill=HALO, width=halo, joint="curve")
        draw.line(pts, fill=MAGENTA, width=width, joint="curve")
        return
    for a, b in zip(pts, pts[1:]):
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        if length < 1:
            continue
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        t = 0
        while t < length:
            t2 = min(length, t + 12)
            seg = [(a[0] + ux * t, a[1] + uy * t), (a[0] + ux * t2, a[1] + uy * t2)]
            draw.line(seg, fill=HALO, width=halo)
            draw.line(seg, fill=MAGENTA, width=width)
            t += 20


def clip_draw(draw, geom, bounds, merc, w, h, width, dashed=False):
    frame = box(*bounds)
    part = geom.intersection(frame)
    if part.is_empty:
        return
    lines = []
    if part.geom_type == "LineString":
        lines = [part]
    elif part.geom_type == "MultiLineString":
        lines = list(part.geoms)
    elif part.geom_type == "GeometryCollection":
        lines = [g for g in part.geoms if g.geom_type == "LineString"]
    for line in lines:
        pts = [xy(x, y, bounds, merc, w, h) for x, y in line.coords]
        draw_line(draw, pts, width, dashed=dashed)


def road_geom(ctx):
    lines = ctx.get("road") or []
    if lines and isinstance(lines[0][0], (int, float)):
        lines = [lines]
    parts = [LineString(line) for line in lines if len(line) >= 2]
    if not parts:
        return None
    return unary_union(parts)


def paint_road(image, plot, ctx, kind):
    road = road_geom(ctx) if ctx else None
    if road is None or not ctx.get("road_pt"):
        return
    w_km, h_km = {"near": (0.35, 0.22), "far": (1.6, 1.0), "region": REGION_KM, "slope": (0.35, 0.22)}[kind]
    bounds = bbox(float(plot["lat"]), float(plot["lon"]), w_km, h_km)
    merc = plot["country"] == "Japan"
    draw = ImageDraw.Draw(image)
    frame = box(*bounds)
    in_frame = road.intersects(frame)
    if in_frame:
        clip_draw(draw, road, bounds, merc, image.width, image.height, 4)
    # The close and wide frames are centred on the pin. On a large lot the
    # road can sit just outside that frame, so the dashed connector is drawn
    # through the frame toward it. When the road is already in view, the
    # connector stops at the road and is omitted if the two touch.
    if not ctx.get("lot_pt"):
        return
    start = ctx["lot_pt"]
    end = ctx["road_pt"]
    gap = math.hypot(end[0] - start[0], end[1] - start[1])
    if in_frame:
        if ctx.get("osm_road_m", 0) < 15 or gap < 1e-5:
            return
        conn = LineString([start, end])
    else:
        # Start at the pin, which is the centre of these frames, so the
        # dashed line stays visible when the lot edge itself is off-frame.
        pin = (float(plot["lon"]), float(plot["lat"]))
        end = ctx["road_pt"]
        dx, dy = end[0] - pin[0], end[1] - pin[1]
        gap = math.hypot(dx, dy)
        if gap < 1e-9:
            return
        conn = LineString([pin, (pin[0] + dx / gap * 0.5, pin[1] + dy / gap * 0.5)])
    clip_draw(draw, conn, bounds, merc, image.width, image.height, 2, dashed=True)


def paint_existing(plots, ctxs):
    for plot in plots:
        ctx = ctxs.get(plot["id"])
        for kind in ("near", "far", "slope"):
            path = os.path.join(OUT_DIR, f"{plot['id']}-{kind}.jpg")
            im = Image.open(path).convert("RGB")
            paint_road(im, plot, ctx, kind)
            save_jpeg(im, path)
        print(f"road {plot['id']}", flush=True)


def regional(plot, ctx, outlines):
    lat, lon = float(plot["lat"]), float(plot["lon"])
    if plot["country"] == "Japan":
        try:
            im = gsi_frame(lat, lon, REGION_KM[0], REGION_KM[1], 12)
        except RuntimeError:
            im = gsi_frame(lat, lon, REGION_KM[0], REGION_KM[1], 11)
    else:
        im = naip_frame(lat, lon, REGION_KM[0], REGION_KM[1])
    im = im.convert("RGB").resize((960, 600), Image.Resampling.LANCZOS)
    bounds = bbox(lat, lon, REGION_KM[0], REGION_KM[1])
    merc = plot["country"] == "Japan"
    draw = ImageDraw.Draw(im)
    geom = outlines.get(plot["id"])
    if geom is not None and not geom.is_empty:
        draw_geom(draw, geom, bounds, merc, 960, 600)
    paint_road(im, plot, ctx, "region")
    if ctx and ctx.get("ski_lat") is not None:
        fx, fy = project(ctx["ski_lon"], ctx["ski_lat"], bounds, merc)
        inside = 0 <= fx <= 1 and 0 <= fy <= 1
        if not inside:
            # Arrow on the edge, toward the resort.
            cx, cy = 0.5, 0.5
            dx, dy = fx - cx, fy - cy
            scale = 0.46 / max(abs(dx), abs(dy), 1e-6)
            fx, fy = cx + dx * scale, cy + dy * scale
        x, y = fx * 960, fy * 600
        r = 7
        draw.ellipse((x - r - 2, y - r - 2, x + r + 2, y + r + 2), fill=HALO)
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))
        label = ctx["ski_name"]
        if len(label) > 36:
            label = label[:35] + "…"
        label = f"{label}  {ctx['ski_km']} km"
        font = ImageFont.truetype(FONT, 18)
        tw = draw.textlength(label, font=font)
        tx = x + 12
        if tx + tw > 948:
            tx = max(8, x - 12 - tw)
        ty = min(max(y - 12, 6), 572)
        draw.text((tx, ty), label, font=font, fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
    path = os.path.join(OUT_DIR, f"{plot['id']}-region.jpg")
    save_jpeg(im, path)


def region_box(plots, pad=0.9):
    south = min(p["lat"] for p in plots) - pad
    north = max(p["lat"] for p in plots) + pad
    west = min(p["lon"] for p in plots) - pad
    east = max(p["lon"] for p in plots) + pad
    return south, west, north, east


def one_plot(plot, outlines, ski):
    lot = outlines.get(plot["id"])
    elements = fetch_roads(plot)
    row = nearest_road(plot, elements, lot) or {}
    found = nearest_ski(plot, ski.get(plot["region"], []))
    if found:
        row.update(found)
        row.update(drive(plot, found))
    print(
        f"{plot['id']} road {row.get('osm_road_m')} {row.get('osm_road_class')} "
        f"ski {row.get('ski_name')} {row.get('ski_km')}",
        flush=True,
    )
    return plot["id"], row


def save_context(ctxs):
    for row in ctxs.values():
        name = row.get("ski_name") or ""
        for banned in ("登記", "地番", "所有者", "owner", "Owner", "lien"):
            name = name.replace(banned, "")
        if name != row.get("ski_name"):
            row["ski_name"] = " ".join(name.split()) or "ski area"
    text = json.dumps(ctxs, ensure_ascii=False)
    for banned in ("登記", "地番", "所有者", "owner", "Owner", "lien"):
        if banned in text:
            raise SystemExit(f"refusing to write context: found {banned}")
    json.dump(stamped("data/snowrecon_context.json", ctxs), open(CONTEXT, "w", encoding="utf-8"), ensure_ascii=False)
    open(CONTEXT, "a").write("\n")


def regional_safe(plot, ctx, outlines):
    last = None
    for _ in range(3):
        try:
            regional(plot, ctx, outlines)
            print(f"region {plot['id']}", flush=True)
            return
        except Exception as e:
            last = e
            time.sleep(1.5)
    raise RuntimeError(f"{plot['id']}: {last}")


def draw_all(plots, ctxs, outlines):
    paint_existing(plots, ctxs)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(regional_safe, plot, ctxs.get(plot["id"]), outlines) for plot in plots]
        for fut in as_completed(futs):
            fut.result()
    print("drew", len(plots), flush=True)


def main():
    import sys

    args = sys.argv[1:]
    plots = json.load(open(SNAPSHOT, encoding="utf-8"))["plots"]
    if "--ids" in args:
        want = set(args[args.index("--ids") + 1].split(","))
        plots = [p for p in plots if p["id"] in want]
    outlines = load_outlines()
    if "--draw-only" in args:
        ctxs = json.load(open(CONTEXT, encoding="utf-8"))
        draw_all(plots, ctxs, outlines)
        return
    ski = {}
    for region in ("Hokkaido", "Iwate", "Montana"):
        group = [p for p in json.load(open(SNAPSHOT))["plots"] if p["region"] == region]
        if not group:
            continue
        ski[region] = fetch_ski(region, *region_box(group))
        print(f"ski loaded {region} {len(ski[region])}", flush=True)
    ctxs = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(one_plot, plot, outlines, ski) for plot in plots]
        for fut in as_completed(futs):
            pid, row = fut.result()
            ctxs[pid] = row
    for plot in plots:
        row = ctxs.get(plot["id"]) or {}
        if row.get("ski_name") and row.get("ski_drive_km") is None:
            row.update(drive(plot, row))
            time.sleep(0.35)
    save_context(ctxs)
    draw_all(plots, ctxs, outlines)
    print("context", len(ctxs), flush=True)


if __name__ == "__main__":
    main()
