"""Run a real merge without site packages, even on a developer's machine."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def test_merge_stdlib(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for name in ("shards", "snowrecon_merge", "snowrecon_permit_rules", "check_snowrecon_privacy",
                 "snowrecon_shard", "snowrecon_inputs"):
        shutil.copy(ROOT / f"scripts/{name}.py", scripts)
    (tmp_path / "data").mkdir()
    for name in ("winners", "forest", "resorts"):
        shutil.copy(ROOT / f"data/snowrecon_{name}.json", tmp_path / "data")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/listings.json").write_text("[]")
    merge = scripts / "snowrecon_merge.py"

    def run():
        # -I removes the script directory too. Add only this fixture's local modules.
        boot = "import runpy,sys; sys.path.insert(0,sys.argv[1]); runpy.run_path(sys.argv[2],run_name='__main__')"
        return subprocess.run([sys.executable, "-S", "-I", "-c", boot, scripts, merge],
                              env={**os.environ, "PYTHONPATH": ""}, capture_output=True, text=True)

    result = run()
    assert result.returncode == 0, result.stderr
    merge.write_text("import shapely\n" + merge.read_text())
    result = run()
    assert result.returncode != 0 and "No module named 'shapely'" in result.stderr
