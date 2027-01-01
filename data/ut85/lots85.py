from next85 import *
from audit import lots

edges.W = lots.WORK = W


def checks(geos):
    lots.areas()
    lots.fee("UT")
    lots.ski()
    for name in lots.SERVICES:
        lots.local_layer(name)
    lots.budget = lambda: int((W / "bytes").read_text())
    jobs = [(("UT", k[3:]), p) for k, p in geos.items()]
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lots.one, jobs))


if __name__ == "__main__":
    narrow()
    rows, g = inventory()
    print(len(g), flush=True)
    checks(g)
