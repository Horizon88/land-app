"""Check pinned OpenSkiMap associations and names, including detached lines."""

from snowrecon_b71_r8_scope import *
import gzip


def lines():
    names = defaultdict(set)
    found = defaultdict(list)
    for x in points:
        for n in x["name"].split(", "):
            names[n.strip().casefold()].add(x["id"])
    pins = {}
    for source in read("docs/snowrecon_b71_r6_census.json")["sources"][1:]:
        url = source["url"]
        assert url.startswith("https://tiles.openskimap.org/geojson/")
        p = T / url.split("/")[-1]
        for i in range(2):
            guard()
            try:
                with requests.get(url, timeout=60, stream=True, allow_redirects=False) as resp:
                    if resp.status_code in (401, 403) or resp.is_redirect:
                        raise PermissionError(url)
                    resp.raise_for_status()
                    h = hashlib.sha256()
                    with gzip.open(p, "wb", compresslevel=1) as f:
                        for b in resp.iter_content(262144):
                            guard()
                            h.update(b)
                            f.write(b)
                break
            except requests.RequestException:
                if i:
                    raise
        assert h.hexdigest() == source["sha256"]
        pins[url] = h.hexdigest()
        with gzip.open(p) as f:
            for line in f:
                if not line.startswith(b'{"geometry"') or b'"JP' not in line:
                    continue
                t = json.loads(line.strip().rstrip(b","))
                a = t["properties"]
                ids = set(names[(a.get("name") or "").strip().casefold()])
                for area in a["skiAreas"]:
                    b = area["properties"]
                    ids.add("B71-R6-" + b["id"][:12])
                    for name in (b.get("name") or "").split(", "):
                        ids.update(names.get(name.strip().casefold(), ()))
                for x in points:
                    if x["id"] in ids:
                        g = sh.force_2d(shape(t["geometry"])).intersection(circle(x))
                        if not g.is_empty:
                            found[x["id"]].append(mapping(g))
        p.unlink()
    write(T / "lines", dict(pins=pins, lines=found))


if __name__ == "__main__":
    lines()
