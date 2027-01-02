from lane125 import *
from native124 import nt, n, b


def process():
    if not (m.D / "disk.json").exists():
        m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
        m.cleanup("start")
    with live(), patch.object(nt, "m", m), patch.object(nt.prev, "m", m), patch.object(
        n.lidar, "get", requests.get
    ), patch.object(n.lidar, "W", m.W), patch.object(n.mosaic, "W", m.W), patch.object(
        b, "W", m.W
    ), patch.object(
        n.measure, "roadfile", nt.prev.roadfile
    ):
        if not (native.folder / "block.npy").exists():
            native.acquire()
        assert m.load("union") == prior("union")
        native.measure()
        with patch.object(
            m,
            "load",
            lambda key: (
                {**prior("results"), **load(key)} if key == "results" else load(key)
            ),
        ):
            roles.run()


if __name__ == "__main__":
    process()
