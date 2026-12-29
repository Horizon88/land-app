import csv
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "scripts"), *sys.path]):
    import snowrecon_policy_report as report

ROOT = report.ROOT
BATCH = json.loads((ROOT / report.inputs.BATCH).read_bytes())
CARDS = {r["snowrecon_id"]: r for r in report.merge.batch_cards(BATCH)}
POLICY = json.loads(report.POLICY.read_bytes())


def test_two_independent_gates():
    ids = ["HB-001", "HB-021", "HB-029"]
    regions = json.loads((ROOT / "docs/snowrecon_snowline.json").read_bytes())["regions"]
    result = report.evaluate({i: CARDS[i] for i in ids}, {i: BATCH["plots"][i] for i in ids}, POLICY, regions)
    assert result["verified_ids"] == ids[:1]
    for name, switch in result["switches"].items():
        assert switch["ids"] == (ids[1:2] if name == "return_graded" else [])
    assert all(c["ids"] == ids[1:] for c in result["combinations"])
    assert result["plots"]["HB-029"]["gates"] == ["floor", "return"]


def test_preview_audited_and_read_only(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    protected = [report.POLICY, report.REAL, ROOT / "docs/snowrecon_v2.json", ROOT / report.inputs.BATCH]
    before = [path.read_bytes() for path in protected]
    report.generate(check=True)
    assert before == [path.read_bytes() for path in protected]
    saved = json.loads((ROOT / report.inputs.POLICY_REPORT).read_bytes())
    real = csv.DictReader(report.REAL.read_text().splitlines())
    preview = csv.DictReader(report.PREVIEW.read_text().splitlines())
    assert preview.fieldnames == real.fieldnames + ["switch needed"]
    live = {row["id"] for row in real}
    assert saved["baseline"] == len(live) == 5
    assert set(saved["verified_ids"]) == live
    assert {row["id"] for row in preview} == set(saved["combinations"][0]["ids"]) <= CARDS.keys() - live
    assert not any(key in json.dumps(saved, ensure_ascii=False) for key in ("所在", "地番", "owner"))


def test_checklist_parity():
    # Execute the actual browser checklist against the very same merged cards.
    js = """
    const fs=require('fs'), html=fs.readFileSync('docs/index.html','utf8');
    const cards=JSON.parse(fs.readFileSync(0,'utf8')), snowValues=new Map();
    const run=new Function('cards','snowValues','snowRead','snowWrite','currency',
      html.slice(html.indexOf('  const snowFlag=value'),html.indexOf('  function snowRoadLine('))+
      `return keys=>{
        for(const k of policyFlags) previewSwitch(k,keys.includes(k));
        return Object.fromEntries(Object.entries(cards).map(([id,r])=>{
          const v=snowFacts(r);
          const blockers=facts=>verifiedChecks.filter(([,,fn])=>fn(facts)!==true).map(([key])=>key);
          return [id,{policy:blockers({...v,snowHold:false}),live:blockers(v)}];
        }));
      };`)(cards,snowValues,()=>null,()=>{},JSON.parse(fs.readFileSync('docs/snowrecon_floor_currency.json','utf8')));
    console.log(JSON.stringify([[],['return_graded'],['Kamikawa'],['return_graded','Kamikawa'],
      ['return_graded','Kamikawa','Tohoku']].map(run)));
    """
    results = json.loads(subprocess.check_output(["node", "-e", js], input=json.dumps(CARDS).encode(), cwd=ROOT))
    # The policy report predates the current-normal overlay. Check both the
    # unchanged scenario and the live checklist with the overlay applied.
    currency = json.loads((ROOT / "docs/snowrecon_floor_currency.json").read_bytes())
    current = {r["id"]: r["G02-22"]["verdict"] for r in currency["sites"]}
    for keys, actual in zip([[], ["return_graded"], ["Kamikawa"], report.PAIR, report.ALL], results):
        trial = report.scenario(POLICY, keys)
        assert set(actual) == set(CARDS)
        for pid, card in CARDS.items():
            expected = report.blockers(card, trial)
            assert actual[pid]["policy"] == expected
            if current.get(pid) == "fail" or (pid not in current and card["batch"].get("planner", {}).get("gate") == "verified"):
                if "floor" not in expected:
                    expected.insert(int("jp_base" in expected), "floor")
            assert actual[pid]["live"] == expected
