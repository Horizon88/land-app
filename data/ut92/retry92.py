"""Retry transport failures only, once, using already verified byte ranges."""

from native92 import *


def retry():
    for k in read(W / "chosen"):
        f = stem(k).with_suffix(".lidar")
        old = f.with_suffix(".transport")
        if (
            f.exists()
            and not old.exists()
            and read(f).get("error")
            in ["ConnectionError", "ConnectTimeout", "ReadTimeout"]
        ):
            f.rename(old)
    measure_new()


if __name__ == "__main__":
    with patch.object(edges.requests, "request", checked):
        retry()
