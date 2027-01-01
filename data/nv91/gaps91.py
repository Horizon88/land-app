from terrain91 import *
import fallback


def gaps():
    fallback.dem.W = W
    for r in queue:
        path = tile(r)
        if path.exists() or not path.with_suffix(".error").exists():
            continue
        if path.with_suffix(".error").read_text() != "KeyError":
            fetch(r)
        if not path.exists():
            fallback.native("NV", r)
            print("COG", r["order"], flush=True)


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        gaps()
