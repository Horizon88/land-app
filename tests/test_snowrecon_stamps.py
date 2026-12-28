"""Exercise projections with disposable inputs. Never rewrite committed evidence."""
import copy
import json
import subprocess

from scripts import snowrecon_inputs as i, snowrecon_stale as stale
from scripts.check_snowrecon_core_usage import violations
from scripts.check_snowrecon_fresh import check


def digests(root, key, data, consumers):
    path = root / key
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data))
    return {p: i.stamp([key], root, product=p)[key] for p in consumers}


def changed(before, after):
    return {p for p in before if before[p] != after[p]}


def test_policy_reads(tmp_path):
    assert i.POLICY_READS.keys() == {p for p, (paths, _) in i.PRODUCTS.items() if i.POLICY in paths}
    base = i.policy()
    stamp = lambda data: digests(tmp_path, i.POLICY, data, i.POLICY_READS)
    before = stamp(base)
    assert before == stamp(dict(base, future_switch=False))
    for key in set.union(*i.POLICY_READS.values()):
        value = {"regions": {"Kamikawa": "v2"}, "SNOWRECON_FLOOR_POLICY": "v2"}.get(key, True)
        assert changed(before, stamp({**base, key: value})) == {
            p for p, keys in i.POLICY_READS.items() if key in keys}


def test_batch_reads(tmp_path):
    assert i.BATCH_READS.keys() == {p for p, (paths, _) in i.PRODUCTS.items() if i.BATCH in paths}
    data = dict(plots={"plot": {}}, near_misses=[dict(failed="road")], belt_resume={"town": {}})
    stamp = lambda data: digests(tmp_path, i.BATCH, data, i.BATCH_READS)
    before = stamp(data)
    assert before == stamp(dict(data, funnel={}, _inputs={}, near_misses=[
        dict(failed="road", replayed={}), dict(failed="boundary")]))
    for section, index in (("plots", "plot"), ("near_misses", 0), ("belt_resume", "town")):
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


def test_independent_policy_additions(tmp_path, monkeypatch):
    # These are the two default-off additions in #135 and #137.
    values = i.policy()
    a, b = "accept_a13_outside", "allow_near_miss_replay"
    base = {k: v for k, v in values.items() if k not in (a, b)}
    paths = [tmp_path / name for name in ("left", "base", "right")]
    for path, policy in zip(paths, ({**base, a: False}, base, {**base, b: False})):
        path.write_text(json.dumps(policy, sort_keys=True, indent=2) + "\n")
    merged = subprocess.check_output(["git", "merge-file", "-p", *paths])
    assert json.loads(merged) == values
    monkeypatch.setattr(i, "policy", lambda root: json.loads(merged))
    for p in i.POLICY_READS:
        assert i.policy_bytes(p, base) == i.policy_bytes(p, values)
        assert not stale.changes(p)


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
    path.write_text(json.dumps(dict(i.policy(), return_graded=True)))
    batch = tmp_path / i.BATCH
    batch.parent.mkdir()
    batch.write_bytes((i.ROOT / i.BATCH).read_bytes())
    monkeypatch.setattr(stale.subprocess, "check_output", lambda *a, **k: (i.ROOT / i.POLICY).read_bytes())
    assert stale.explain(i.BATCH, i.POLICY, tmp_path) == f"{i.POLICY} (return_graded)"
    monkeypatch.setattr(stale.subprocess, "check_output", lambda *a, **k: path.read_bytes())
    assert stale.explain(i.BATCH, i.POLICY, tmp_path) == i.POLICY
