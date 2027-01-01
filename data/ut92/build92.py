from ruby92 import *
import snowrecon_lot_flags as f


def footprint():
    with patch.object(f, "get", lambda url, **kw: edges.get(url, params=kw).json()):
        try:
            result = dict(m2=f.footprints(site["outline"]))
        except Exception as e:
            result = dict(error=status(e))
    write(W / "ms", result)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        footprint()
