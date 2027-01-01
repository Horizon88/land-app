"""Source keys from verified site envelopes, no traced boundaries."""

from snowrecon_b71_r14_sources import *
from snowrecon_b71_r13_images import tiles


def groups():
    for d in prev()["sites"][:3]:
        yield d["id"], geom(dict(k=K, group=d["group"]))
    row = read(inp.B71_R10)["rows"][0]
    yield row["shape"], shape(row["geometry"])
    row = read(OLD + ".json")["forest"]["expansions"][0]
    yield row["shape"], geom(dict(row, k="15225"))


if __name__ == "__main__":
    keys = {}
    for h, g in groups():
        keys[h] = ["gazo3/" + k + ".jpg" for k in tiles(g, 14)]
    print(keys, flush=True)
    write(T / "photoindex", keys)
    if "--fetch" in sys.argv:
        for key in sorted(set(sum(keys.values(), []))):
            get(key.replace("/", "-"), "https://cyberjapandata.gsi.go.jp/xyz/" + key)
    # Three distinct base tiles as a second, explicitly partial historical sample.
    xs = prev()["sites"][:3] + [
        read(inp.B71_R10)["rows"][0],
        read(OLD + ".json")["forest"]["expansions"][0],
    ]
    for x, h in zip(xs, keys):
        i, j = map(int, core.tile_xy(*x["lift"]["line"][0][::-1], 15))
        keys[h].append(f"ort_USA10/15/{i}/{j}.png")
    write(T / "photoindex", keys)
    if "--fetch" in sys.argv:
        for key in sorted({u[-1] for u in keys.values()}):
            get(key.replace("/", "-"), "https://cyberjapandata.gsi.go.jp/xyz/" + key)
