from native85 import *


def backup():
    out = {}
    for k in read(W / "chosen"):
        if "070980003" not in k:
            continue
        p = sh.from_wkb(stem(k).with_suffix(".wkb").read_bytes())
        d = {}
        try:
            mosaic.state((stem(k).stem, p))
            d["ugrc"] = read(W / (stem(k).stem + ".ut"))
        except Exception as e:
            d["ugrc_error"] = status(e)
        try:
            d["additional"] = sorted(set(n.products(p)) - set(products("UT", p)))
        except Exception as e:
            d["tnm_error"] = status(e)
        out[k] = d
    write(W / "backup", out)
    print(str(out)[:490])


if __name__ == "__main__":
    backup()
