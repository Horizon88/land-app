"""Pin local survey products and the independent refinement reservation."""

from pathlib import Path
import re, subprocess
from snowrecon_b71_r7_scope import sha, write, fingerprint

REF = "e9f8cf0477a053af90636102eb4a53ffc88c97cb"
SCOPE = Path("scripts/snowrecon_b71_r10_scope.json")


def inputs():
    for p in sorted(Path("docs").glob("snowrecon_*.json")):
        if (
            re.fullmatch(
                r"snowrecon_((hok_)?b71(_r[1-9])?(_\w+)?|otaru_r14[23]|snow_r141|r(14[4-9]|15[0-3])(_census)?|free_base|crb_station|tbar_road)",
                p.stem,
            )
            and "b71_r10" not in p.stem
        ):
            yield str(p), p.read_bytes()
    for p in subprocess.check_output(["git", "ls-tree", "-r", "--name-only", REF]).decode().splitlines():
        if re.search(r"/snowrecon_r15[4-7](_\w+)?\.json$", p):
            yield p, subprocess.check_output(["git", "show", REF + ":" + p])


def freeze():
    files = {}
    reserved = set()
    for p, b in inputs():
        files[p] = sha(b)
        if "r157" in p:
            reserved.update(x.decode() for x in re.findall(rb"\b[0-9a-f]{64}\b", b))
    assert "scripts/snowrecon_r157_subsets.json" in files
    write(
        SCOPE,
        dict(
            base="ab2e541e0b4486580a78673b77f689722f545aa6",
            ref=REF,
            files=files,
            reserved=sorted(reserved),
            method=sha(Path("scripts/snowrecon_b71_r10.md").read_bytes()),
        ),
    )


if __name__ == "__main__":
    freeze()
