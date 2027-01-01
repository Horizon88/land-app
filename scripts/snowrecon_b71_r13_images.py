"""Select historical photo tiles intersecting the 100 m search envelopes."""

from snowrecon_b71_r13_native import *
import snowrecon_b71_r12_sources as web


def tiles(g, z):
    w, s, e, b = v.geo(v.local(g).buffer(100)).bounds
    left, top = core.tile_xy(b, w, z)
    right, bottom = core.tile_xy(s, e, z)
    return [
        f"{z}/{i}/{j}"
        for i in range(int(left), int(right) + 1)
        for j in range(int(top), int(bottom) + 1)
    ]


if __name__ == "__main__":
    for z in [14, 15, 16]:
        rows = {q["shape"]: tiles(geom(q), z) for q in select()}
        keys = sorted(set(sum(rows.values(), [])))
        print(z, len(keys), flush=True)
        if str(z) in sys.argv:
            write(T / "imagekeys", rows)
            for layer in ["gazo1", "gazo2"]:
                for key in keys:
                    if len(web.log) >= 59:
                        break
                    subprocess.run(["df", "-h", "."], check=True)
                    web.get(
                        layer + "-" + key.replace("/", "-") + ".jpg",
                        f"https://cyberjapandata.gsi.go.jp/xyz/{layer}/{key}.jpg",
                    )
