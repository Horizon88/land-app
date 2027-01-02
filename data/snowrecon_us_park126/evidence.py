from desk import *
from pypdf import PdfReader
import logging

logging.getLogger("pypdf").setLevel(logging.ERROR)


def collect():
    log = {
        v["kind"]: v
        for v in map(json.loads, (D / "disk.jsonl").read_text().splitlines())
        if v.get("url")
    }

    def record(k):
        v = log[k]
        return dict(source=v["url"], utc=v["utc"], http=v["status"])

    def page(k):
        v = record(k)
        if v["http"] != 200:
            return dict(v, result="unknown (sources)")
        b = (W / k).read_bytes()
        if b.startswith(b"%PDF"):
            pdf = PdfReader(io.BytesIO(b))
            text = " ".join(z.extract_text() or "" for z in pdf.pages)
            v.update(pages=len(pdf.pages))
        else:
            soup = BeautifulSoup(b, "html.parser")
            if soup.title and "404" in soup.title.get_text():
                return dict(v, result="unknown (404 page)")
            text = soup.get_text(" ", strip=True)
        hits = {
            token: len(re.findall(token, text, re.I))
            for token in [
                lot,
                "Quaking Ash",
                "Mans Foot",
                "Cinnabar Basin",
                "ski resort",
                "ski club",
            ]
        }
        return dict(
            v,
            characters=len(text),
            matches=hits,
            result=(
                "text screen only" if len(text) > 80 else "unknown (no readable text)"
            ),
        )

    out = dict(
        date="2027-01-02",
        recorded_class="ranch_entity",
        count=1,
        subdivision_documents={
            k: page(k)
            for k in ["planning", "subdivision", "zoning"]
            + ["doc" + str(i) for i in range(15)]
        },
        sale={
            k: page(k)
            for k in [
                "land",
                "landsearch",
                "landwatch",
                "realtor",
                "zillow",
                "hall",
                "swan",
                "fay",
            ]
        },
        sale_status="unknown",
        deed_limits="unknown",
        exchange="unknown",
        winter_access="unknown",
    )
    out["patents"] = dict(
        PLSS=record("PLSS"),
        sections=[
            dict(
                plss=v["PLSSID"],
                section=v["FRSTDIVNO"],
                intersection_m2=o.intersection(g).area,
            )
            for o, v in features("PLSS")
            if o.intersects(g)
        ],
        search=record("patent17"),
        documents=None,
        reservations="unknown (401 on section 17, host stopped before marginal section 18)",
        portal=record("GLO"),
    )
    layers = {}
    for k in [
        "state",
        "mlr",
        "PAD",
        "NCED",
        "historical",
        "MLRS",
        "NEPA",
        "row",
        "MTroads",
        "gtlf",
        "limited",
    ]:
        featureset = read(W / k)
        assert not featureset.get("exceededTransferLimit") and "features" in featureset
        geom = sh.union_all([o for o, v in features(k)])
        layers[k] = dict(
            record(k),
            search_buffer_m=(
                4500
                if k in ["row", "MTroads", "gtlf", "limited"]
                else 200 if k == "historical" else 1200
            ),
            count=len(featureset["features"]),
            area_m2=geom.intersection(g).area,
            distance_m=g.distance(geom) if not geom.is_empty else None,
            routes={
                key: dict(
                    overlap_m=geom.intersection(o).length,
                    distance_m=o.distance(geom) if not geom.is_empty else None,
                )
                for key, o in paths.items()
            },
        )
    out["layers"] = layers
    out["sources"] = {
        k: record(k)
        for k in [
            "cadastre",
            "clubs",
            "IRS",
            "FSski",
            "ski",
            "permit",
            "special",
            "forest",
            "FSuse",
            "edw",
            "exchange",
            "exchangeFS",
            "records",
            "designation",
            "designmap0",
            "agency",
            "county2",
            "usfs",
            "usfsretry",
            "mvum",
            "mvumretry",
            "OSV",
            "bridges",
            "MDT_off",
            "MDT_on",
            "plow",
            "framework",
            "tree",
            "forecast",
        ]
    }
    out["mapping"] = (
        "State cadastral, MLR, PAD-US easement and NCED envelopes returned no polygons. Null distances mean no feature in the query. No inference on recorded rights."
    )
    out["rule10"] = (
        "No direct match. Custer Gallatin permit polygon distance unknown. Forest pages unavailable. ArcGIS search yielded backcountry zones, not verified permits. Indirect control, parent LLCs and leases unresolved."
    )
    out["forecast"] = [
        dict(zone=v["name"], center=v["center"], within=bool(o.covers(g)))
        for o, v in features("forecast")
        if o.intersects(g)
    ]
    save(D / "diligence.json", out)
    peak = read(D / "gnis.json")[0]
    peak["elevation_m"] = float(read(W / "epqs")["value"])
    save(
        D / "peak.json",
        dict(
            viewer="D-us-ends123-ee562611ab30baa4",
            inventory="prepared (not yet reported)",
            origin=read(D / "reproduction.json")["high"],
            peak=peak,
            photos=[],
            status="unknown",
            association="unresolved",
            basis="Nearest GNIS summit above the native high cell, not a verified ridge connection.",
            reason="Photo search incomplete. Commons search service busy. No attributable match verified.",
            sources={
                k: record(k)
                for k in [
                    "gnis",
                    "epqs",
                    "osm",
                    "commons",
                    "openverse",
                    "peakbagger",
                    "summitpost",
                    "flickr",
                    "wiki",
                    "usgs",
                ]
            },
        ),
    )
    v = rows[5]
    save(
        D / "rank78.json",
        dict(
            date="2027-01-02",
            source="ends123/grid5",
            lots=v["parcels"],
            fit=v["governing_fit"],
            margin_m=v["start_margin_m"],
            capacity_before=v["guard"]["at_combined_fit"]["days"],
            capacity_after=v["terrain"]["days"],
            role=v["guard"]["role"],
            longest=v["native"]["sweep"]["longest"],
            short_m=150 - v["terrain"]["return_m"],
            road_excess_m=v["terrain"]["road_m"] - 1000,
            status="short return and road beyond threshold",
        ),
    )


if __name__ == "__main__":
    collect()


def profile():
    v = read(D / "peak.json")
    path = sh.LineString([xy(*pt) for pt in (v["origin"]["point"], v["peak"]["point"])])
    samples = []
    for n in range(1, 10):
        pt = ll(*path.interpolate(n / 10, normalized=True).coords[0])
        b = get(
            "profile" + str(n),
            "https://epqs.nationalmap.gov/v1/json",
            dict(x=pt[0], y=pt[1], wkid=4326, units="Meters", includeDate="false"),
        )
        z = float(json.loads(b)["value"]) if b else None
        samples.append(dict(fraction=n / 10, point=pt, elevation_m=z))
    v["straight_profile"] = samples
    save(D / "peak.json", v)
