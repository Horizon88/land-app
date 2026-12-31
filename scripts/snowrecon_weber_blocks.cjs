// Extend only the display cutoff of #461's frozen ranking harness.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const frozen=require('../docs/snowrecon_us/weber-blocks/rank.json');
assert.equal(frozen.sha,'b9b95575b187de49da99604a61e1e814f9c156b5');
const src=execFileSync('git',['show',frozen.sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
  .replace(/^const sha=.*$/m,`const sha='${frozen.sha}';`)
  .replace('slice(0,5)','slice(0,90)')
  .replace('console.log(JSON.stringify({sha,...result}))','verify(sha,result.sites)');
function verify(sha,rows){
  const sites=rows.filter(r=>[57,71,73,76,79,82,83,87,90].includes(r.rank));
  assert.deepEqual({sha,sites},frozen);
  console.log('Verified ranks',sites.map(s=>s.rank));
}
new Function('require','process','verify',src)(require,process,verify);
