"""Meter for the Wyoming access and station review."""

from lane124 import read, util, Path, requests, f, patch
import shapely as sh

spec = util.spec_from_file_location("run128", "data/ut124/lane124.py")
run = util.module_from_spec(spec)
spec.loader.exec_module(run)
m = run.m
m.D = Path("data/wy128")
m.W = Path(".west/wy128-scratch")
m.marker = ".lane-UsaD128"
load = m.load


if __name__ == "__main__":
    assert not (m.D / "disk.json").exists()
    m.save("disk", dict(requests=[], bytes=0, cleanup=[]))
    m.cleanup("start")
