from live90 import *
import flags81


def run():
    ids = [k.split("|")[-1] for k in read(W / "cache")["checks"]]
    g = get_geo("Cache", ids)
    write(W / "Cache.geo", {k: v.wkb_hex for k, v in g.items()})

    def save(_, data):
        write(
            W / "indicators",
            {k: {a: b for a, b in v.items() if a != "zone"} for k, v in data.items()},
        )

    with patch.object(flags81, "cache_ids", lambda: ids), patch.object(
        flags81, "ROOT", ids[0]
    ), patch.object(flags81, "W", W), patch.object(flags81, "save", save):
        flags81.flags()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
