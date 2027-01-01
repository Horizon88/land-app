"""Operating areas outside Cache. No assessor response leaves memory."""

from aff81 import *
from grid import counties


def countycheck(job):
    c, geom = job
    try:
        url = SOURCE.format(c.replace(" ", "") + "_LIR")
        data = retrieve(url, f="json").json()
        fields = [a["name"] for a in data["fields"]]
        available = [x for x in fields if re.search("MAIL|OWNER", x, re.I)]
        print(c, available, flush=True)
        return c, dict(status="schema_checked", identity_fields=len(available))
    except Exception as exc:
        return c, dict(status=status(exc))


if __name__ == "__main__":
    areas = operating()
    polys = {
        name: transform(project(4326, 32612), g) for name, g in areas.values() if g.area
    }
    coverage = {
        c: sorted(n for n, g in polys.items() if g.intersects(p))
        for c, p in counties().items()
        if c != "Cache"
    }
    jobs = [(c, ns) for c, ns in coverage.items() if ns]
    with ThreadPoolExecutor(4) as pool:
        save(
            "coverage",
            {c: dict(v, areas=coverage[c]) for c, v in pool.map(countycheck, jobs)},
        )
