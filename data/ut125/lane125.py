"""Isolated v21.25 meter and read-only access to the previous survey."""

from lane124 import f, read, util, Path, patch, requests, ids
from contextlib import contextmanager
import native124 as native, roles124 as roles

spec = util.spec_from_file_location("run125", "data/ut124/lane124.py")
run = util.module_from_spec(spec)
spec.loader.exec_module(run)
m = run.m
m.D = Path("data/ut125")
m.W = Path(".west/ut125-scratch")
m.marker = ".lane-UsaD125"


def prior(key):
    return read("data/ut124/" + key + ".json")


def load(key):
    if key == "layouts":
        return [dict(v, shortlist=not v["shortlist"]) for v in prior(key)]
    if key == "cuts":
        return prior(key)
    return read(m.D / (key + ".json"))


m.load = load


@contextmanager
def live():
    with run.live(), patch.object(native, "m", m), patch.object(
        roles, "m", m
    ), patch.object(native, "folder", m.W / "union"), patch.object(
        roles, "folder", m.W / "union"
    ):
        yield
