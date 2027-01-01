from public94 import *
import title91, diligence81 as d


def run():
    keys = ["UT|Cache|16-012-0001", "UT|Cache|16-012-0004"]
    with patch.object(
        title91,
        "read",
        lambda f: dict(lots=keys) if str(f) == "data/nv90/review.json" else read(f),
    ):
        title91.run()
    u = d.u
    u.sales()
    try:
        u.access()
        with patch.object(lf, "get", get), patch.object(lf, "CACHE", u.ID):
            lf.plow(u.W)
    except Exception as ex:
        print(status(ex))
        write(u.W / "road-error", status(ex))


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        run()
