"""Review the ranked blocks as connected sites without promoting any coarse result."""

from mechanics102 import combos

from blocks import *
import snowrecon_search_gate2_private as s2p
from pyproj import Transformer
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_origin
from rasterio.features import geometry_mask
from snowrecon_neighbour_evidence import w
import measure

cal = read(US / "id74/calibration.json")["corridor"]["calibration"]


def resorts():
    names = [
        "Brundage Mountain",
        "Schweitzer Mountain Resort",
        "Sun Valley - Dollar Mountain",
        "Kelly Canyon Ski Resort",
        "Lookout Pass",
        "Tamarack Resort",
        "Bald Mountain Ski Area",
        "Sun Valley - Bald Mountain",
        "Silver Mountain Resort",
    ]
    result = {}
    for line in next((CACHE.parent / "openskimap").glob("78b31b*.geojson")).open("rb"):
        if not line.startswith(b'{"geometry"'):
            continue
        a = json.loads(line.rstrip(b",\n\r"))
        p = a["properties"]
        if p.get("status") != "operating":
            continue
        g = sh.make_valid(sh.force_2d(sh.geometry.shape(a["geometry"])))
        if g.is_empty or not sh.box(-119, 40, -110, 50).intersects(g):
            continue
        key = p.get("name") if p.get("name") in names else p["id"]
        result[key] = transform(xy, g)
    assert set(names) <= result.keys()
    write(D / "resorts.json", {k: result[k].geom_type for k in names})
    return result


def ranked():
    bs = [b for p in sorted(W.glob("*.rank")) for b in read(p)["blocks"]]
    return sorted(
        [b for b in bs if b["priority"] is not None],
        key=lambda b: (-b["priority"], b["county"], b["corner"]),
    )


def terrain(p):
    fwd, inv, epsg = w.projector(transform(ll, p).centroid.x)
    geo = transform(ll, p)
    private = polygon(transform(fwd, geo))
    left, b, r, top = private.buffer(1000).bounds
    t = from_origin(left, top, 10, 10)
    z = np.full((int((top - b) / 10) + 1, int((r - left) / 10) + 1), np.nan, "float32")
    extent = transform(inv, private.buffer(1000))
    spans = prepare(extent)
    if (
        spans
        and sum(b - a + 1 for k, a, b in spans) + int((W / "bytes").read_text())
        < 870 * 2**20
    ):
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(lambda t: dem.part(*t), spans))
        ds.cache_clear()
    if prepare(extent):
        return dict(status="halo pending")
    for k in dem.tiles(extent):
        src = ds(k)
        win = src.window(*extent.bounds).round_offsets().round_lengths()
        win = win.intersection(rio.windows.Window(0, 0, src.width, src.height))
        v = src.read(1, window=win, masked=True).filled(np.nan)
        reproject(
            v,
            z,
            src_transform=src.window_transform(win),
            src_crs=src.crs,
            dst_transform=t,
            dst_crs=epsg,
            src_nodata=np.nan,
            dst_nodata=np.nan,
            init_dest_nodata=False,
            resampling=Resampling.bilinear,
        )
    if not np.isfinite(
        z[geometry_mask([private.buffer(510)], z.shape, t, invert=True)]
    ).all():
        return dict(status="halo incomplete")
    fit = gate.site_fit(geo)
    out = dict(
        fit={k: fit[k] for k in ("n", "r2", "floor_m", "status")},
        status="no connected descent",
        proxy_m=0,
    )
    for j, r in enumerate(
        s2p.paths(z, t, private=private, source_sha256=s2p.source_hash(private))
    ):
        if j == 0:
            out.update(
                proxy_m=r["drop_m"],
                shortfall_m=150 - r["drop_m"],
                status="below calibrated shortlist",
            )
        if not gate.shortlist(r["drop_m"], cal)["keep"]:
            break
        upper = gate.upper(z, t, r["cells"][0], fit["floor_m"], True)
        if j == 0:
            out.update(upper=upper, status="S3 short")
        if upper["keep"]:
            out.update(
                upper=upper,
                route_m=r["drop_m"],
                status=(
                    "native queue" if fit["status"] == "qualified" else fit["status"]
                ),
            )
            break
    return out


def run():
    fee, _, tribe = edge.layers("id")
    ski = resorts()
    bs = ranked()[:20]
    for c in sorted({b["county"] for b in bs}):
        path = W / (c + ".layouts")
        if path.exists():
            continue
        tag = read(W / (c + ".log"))["region"].split()[0]
        layers = {
            "fee": fee,
            "tribal": tribe,
            **{k: tree(g for i, g in rows(k + tag)) for k in ("idl", "sma")},
        }
        lots = dict(rows(c))
        keys = list(lots)
        idx = sh.STRtree(list(lots.values()))
        heights = read(W / (c + ".heights"))
        needed = set(i for b in bs if b["county"] == c for i in b["parts"])
        neighbours = {
            i: [
                keys[j]
                for j in idx.query(lots[i], predicate="intersects")
                if keys[j] != i
            ]
            for i in needed
        }
        attrs = compare(c, sorted(needed.union(*neighbours.values())))
        records = {}
        sites = []
        private = {}
        linked = defaultdict(set)
        for i in sorted(needed):
            print(c, i, flush=True)
            p = lots[i]
            pid, key, kind = attrs[i]
            checks, q = bounds(p, layers)
            private[i] = q
            near = min((p.distance(g), k) for k, g in ski.items())
            links = []
            for j in neighbours[i]:
                neighbour = lots[j]
                large = sh.get_num_coordinates(neighbour) > 500
                if large:
                    neighbour = polygon(
                        sh.clip_by_rect(neighbour, *p.envelope.buffer(50).bounds)
                    )
                rel = contact(p, neighbour)
                if large and rel["depth_m"] >= 49:
                    rel["depth_lower_bound"] = True
                eq = same(key, attrs[j][1])
                if eq and rel["connected"] and j in needed:
                    linked[i].add(j)
                links.append(dict(feature=j, same=eq, **rel))
            records[i] = dict(
                parcel=pid,
                kind=kind,
                cuts=checks,
                neighbours=links,
                nearest_m=near[0],
                rule10=(
                    "operating map intersects • unresolved"
                    if near[0] == 0
                    else "unresolved"
                ),
                built="unknown",
                value="unknown",
            )
        for pos, b in enumerate(bs, 1):
            if b["county"] != c:
                continue
            roots = {
                i for i in b["parts"] if heights.get(str(i), {}).get("floor_triage")
            }
            for ids in combos(b["parts"], linked, roots):
                a = dict(
                    rank=pos, parts=ids, county=c, candidate=False, rule10="unresolved"
                )
                failures = [
                    k for i in ids for k, v in records[i]["cuts"].items() if not v["ok"]
                ]
                if failures:
                    a.update(status="boundary review", sources=sorted(set(failures)))
                elif any(not records[i]["nearest_m"] for i in ids):
                    a.update(status="operating map review")
                else:
                    p = sh.union_all([private[i] for i in ids])
                    if len(ids) > 1 and any(
                        not any(
                            private[i].intersection(private[j]).length > 0
                            for j in ids
                            if i != j
                        )
                        for i in ids
                    ):
                        a.update(status="disconnected after clipping")
                    else:
                        a.update(terrain(p))
                        if a["status"] == "native queue":
                            a["shape"] = p.wkb_hex
                sites.append(a)
            print(
                c, pos, len(b["parts"]), Counter(a["status"] for a in sites), flush=True
            )
        write(path, dict(records=records, sites=sites))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
