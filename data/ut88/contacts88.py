from next88 import *
import lots85


def next_checks():
    resume()
    rows, geo = inventory88()
    print(len(rows), list(geo), flush=True)
    lots85.W = W
    lots85.checks(geo)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", guarded):
        next_checks()
