"""Exercise projections with disposable inputs. Never rewrite committed evidence."""
import copy
import json
import subprocess

import pytest

from scripts import snowrecon_inputs as i, snowrecon_stale as stale
from scripts.check_snowrecon_core_usage import violations
from scripts.check_snowrecon_fresh import check


def digests(root, key, data, consumers):
    path = root / key
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(i.encode_policy(data) if key == i.POLICY else json.dumps(data).encode())
    return {p: i.stamp([key], root, product=p)[key] for p in consumers}


def changed(before, after):
    return {p for p in before if before[p] != after[p]}


def test_policy_reads(tmp_path):
    assert i.POLICY_READS.keys() == {p for p, (paths, _) in i.PRODUCTS.items() if i.POLICY in paths}
    base = i.policy()
    stamp = lambda data: digests(tmp_path, i.POLICY, data, i.POLICY_READS)
    before = stamp(base)
    assert before == stamp(dict(base, return_graded=False, allow_skithrough=False))
    for key in set.union(*i.POLICY_READS.values()):
        value = {"mesh_src": "G02-22", "tbar_role": "flag", "regions": {"Kamikawa": "v2"}, "SNOWRECON_FLOOR_POLICY": "v2"}.get(key, True)
        assert changed(before, stamp({**base, key: value})) == {
            p for p, keys in i.POLICY_READS.items() if key in keys}


def test_batch_reads(tmp_path):
    assert i.BATCH_READS.keys() == {p for p, (paths, _) in i.PRODUCTS.items() if i.BATCH in paths}
    data = dict(plots={"plot": {}}, near_misses=[dict(failed="road", reserved_id="reserved")], belt_resume={"town": {}},
                northern={"town": {}}, outside={"town": {}}, sources={})
    stamp = lambda data: digests(tmp_path, i.BATCH, data, i.BATCH_READS)
    before = stamp(data)
    assert before == stamp(dict(data, funnel={}, _inputs={}, near_misses=[
        dict(failed="road", reserved_id="reserved", replayed={}), dict(failed="relief")]))
    assert changed(before, stamp(dict(data, sources={"osm": "changed"}))) == {i.RETURN_SCALE}
    boundary = dict(data, near_misses=data["near_misses"] + [dict(failed="boundary")])
    assert changed(before, stamp(boundary)) == {i.RETURN_SCALE}
    for section, index in (("plots", "plot"), ("near_misses", 0), ("belt_resume", "town"),
                           ("northern", "town"), ("outside", "town")):
        for field in set().union(*(r.get(section, ()) for r in i.BATCH_READS.values())):
            trial = copy.deepcopy(data)
            trial[section][index][field] = "changed"
            assert changed(before, stamp(trial)) == {
                p for p, r in i.BATCH_READS.items() if field in r.get(section, ())}, field


def test_legacy_digests():
    for product in i.PRODUCTS:
        stored = json.loads((i.ROOT / product).read_bytes())["_inputs"]
        keys = set(stored) & {i.VIEW_MANIFEST, i.PLOTS, "data/snowrecon_snowline.json"}
        if product in (i.GRID, i.TARGETS):
            keys.add(i.POLICY)
        if keys:
            actual = i.stamp(i.dependencies(product))
            assert all(stored[k] == actual[k] for k in keys)


@pytest.mark.parametrize("keys", [
    ("accept_a13_outside", "allow_near_miss_replay"),  # #135 and #137
    ("allow_skithrough", "return_graded"),  # opposite sides of regions
])
def test_independent_policy_additions(tmp_path, monkeypatch, keys):
    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "rerere.enabled=false", *args],
            cwd=tmp_path, text=True).strip()

    path = tmp_path / i.POLICY
    path.parent.mkdir()

    def commit(values):
        path.write_bytes(i.encode_policy(values))
        git("add", i.POLICY)
        git("commit", "-qm", "policy")
        return git("rev-parse", "HEAD")

    base = {k: v for k, v in i.policy().items() if k not in keys}
    expected = {**base, **dict.fromkeys(keys, False)}
    git("init", "-q")
    parent = commit(base)
    additions = []
    for key in keys:
        git("checkout", "-q", "--detach", parent)
        additions.append(commit({**base, key: False}))

    read = type(path).read_bytes
    for first, second in (additions, additions[::-1]):
        git("checkout", "-q", "--detach", parent)
        git("cherry-pick", first, second)
        assert i.policy(tmp_path) == expected
        # Exercise the real loader and product stamps against the merged file.
        merged = path.read_bytes()
        with monkeypatch.context() as m:
            m.setattr(type(path), "read_bytes", lambda p: merged if p == i.ROOT / i.POLICY else read(p))
            for product in i.POLICY_READS:
                assert i.policy_bytes(product, base) == i.policy_bytes(product, expected)
                assert not stale.changes(product)


@pytest.mark.parametrize("value", [False, True])
def test_unregistered_policy_key(tmp_path, value):
    path = tmp_path / i.POLICY
    path.parent.mkdir()
    path.write_bytes(i.encode_policy(dict(i.policy(), accept_new_gate=value)))
    with pytest.raises(ValueError, match="unregistered policy keys.*accept_new_gate"):
        i.stamp([i.POLICY], tmp_path, product=i.BATCH)


def test_policy_layout(tmp_path):
    path = tmp_path / i.POLICY
    path.parent.mkdir()
    raw = (i.ROOT / i.POLICY).read_bytes()
    lines = raw.splitlines(keepends=True)
    lines[1], lines[2] = lines[2], lines[1]
    for invalid in (json.dumps(i.policy()).encode(), b"".join(lines)):
        assert json.loads(invalid) == i.policy()
        path.write_bytes(invalid)
        with pytest.raises(ValueError, match="sorted policy"):
            i.policy(tmp_path)


def test_calibration_dependencies():
    assert i.POLICY_READS[i.RETURN_SCALE] == i.FLOOR | i.SURFACE | {"tbar_role"}
    assert i.POLICY_READS[i.MINYURIN] == i.GATES | {"regions"}
    assert i.BATCH_READS[i.MINYURIN]["plots"] == i.READY | {"hoan_pct", "kokuyu_pct"}
    assert not stale.changes(i.RETURN_SCALE)
    assert not stale.changes(i.MINYURIN)


def test_pipeline_dependencies():
    assert i.POLICY_READS[i.PIPELINE] == i.FLOOR | i.GATES
    assert i.BATCH_READS[i.PIPELINE] == {"plots": i.READY}
    assert {"municipality", "lane", "parcels", "base_parcels", "skithru_parcels",
            "terrain_basis", "coverage_ratio", "parcel_geometries", "chiban_source"} <= i.READY
    assert not stale.changes(i.PIPELINE)


def test_closed_batch_and_raw_policy(tmp_path, capsys):
    path = tmp_path / i.BATCH
    path.parent.mkdir()
    path.write_text('{"unexpected":{}}')
    assert check(tmp_path)
    assert "unknown batch sections" in capsys.readouterr().out
    source = tmp_path / "snowrecon_example.py"
    source.write_text('read("scripts/snowrecon_policy.json")')
    assert list(violations(source)) == [(1, "raw policy path")]


def test_stale_order_and_read_only(tmp_path, capsys, monkeypatch):
    path = tmp_path / i.POLICY
    path.parent.mkdir()
    path.write_bytes((i.ROOT / i.POLICY).read_bytes())
    original = path.read_bytes()
    dirty = {i.BATCH, i.HANDOFF_AUDIT, i.POLICY_REPORT, i.RESTATION}
    monkeypatch.setattr(stale, "changes", lambda p, root: [i.POLICY] if p in dirty else [])
    monkeypatch.setattr(stale, "explain", lambda product, key, root: key)
    assert stale.main(tmp_path) == 1
    out = capsys.readouterr().out
    assert f"{i.BATCH} <- {i.POLICY}" in out
    assert out.index("batch.py") < out.index("handoff_audit.py") < out.index("policy_report.py") < out.index("--restation")
    assert path.read_bytes() == original


def test_explain_only_proven_policy_changes(tmp_path, monkeypatch):
    path = tmp_path / i.POLICY
    path.parent.mkdir()
    path.write_bytes(i.encode_policy(dict(i.policy(), return_graded=True)))
    batch = tmp_path / i.BATCH
    batch.parent.mkdir()
    batch.write_bytes((i.ROOT / i.BATCH).read_bytes())
    monkeypatch.setattr(stale.subprocess, "check_output", lambda *a, **k: (i.ROOT / i.POLICY).read_bytes())
    assert stale.explain(i.BATCH, i.POLICY, tmp_path) == f"{i.POLICY} (return_graded)"
    monkeypatch.setattr(stale.subprocess, "check_output", lambda *a, **k: path.read_bytes())
    assert stale.explain(i.BATCH, i.POLICY, tmp_path) == i.POLICY
