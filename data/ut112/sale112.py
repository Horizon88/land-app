from maps112 import *
import snowrecon_sale_title as market


def run():
    ids = CACHE.split("|")[-1]
    g = transform(s.project(32612, 4326), sh.union_all(list(geos(CACHE).values())))
    row = dict(
        id=ids,
        lots=ids.split("+"),
        county="Cache",
        state="UT",
        geometry=sh.geometry.mapping(g),
    )
    out = []
    for file in market.listing_sources():
        with patch.object(market, "listing_sources", lambda: [file]):
            sources, results = market.sales([row])
        out.append(
            {
                **{
                    k: sources[0][k]
                    for k in ["file", "refreshed", "checked_on", "sha256"]
                },
                **{k: results[ids][k] for k in ["result", "listed_count", "radius_m"]},
            }
        )
    write(D / "sale.json", out)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guard102):
        run()
