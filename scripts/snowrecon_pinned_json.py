"""Read a public JSON snapshot from Git, with a digest-checked fallback for shallow clones."""
import hashlib
import json
import subprocess

from snowrecon_inputs import ROOT


def pinned(commit, path, digest):
    proc = subprocess.run(["git", "show", commit + ":" + path], cwd=ROOT, capture_output=True)
    raw = proc.stdout if not proc.returncode else subprocess.check_output([
        "curl", "-fsSL", "--retry", "2", "--max-time", "90",
        f"https://raw.githubusercontent.com/Horizon88/land-app/{commit}/{path}",
    ])
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(path)
    return json.loads(raw)
