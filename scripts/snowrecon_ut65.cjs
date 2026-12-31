// Extend only the display cutoff of #461's frozen ranking harness.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const frozen=require('../docs/snowrecon_us/ut65/rank.json');
assert.equal(frozen.sha,'b9b95575b187de49da99604a61e1e814f9c156b5');
const src=execFileSync('git',['show',frozen.sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
  .replace(/^const sha=.*$/m,`const sha='${frozen.sha}';`)
  .replace('slice(0,5)','slice(0,310)')
  .replace('console.log(JSON.stringify({sha,...result}))','verify(sha,result.sites)');
function verify(sha,rows){
  const sites=rows.filter(r=>[267,278,279,286,307,308,309,310].includes(r.rank));
  assert.deepEqual({sha,sites},frozen);
  console.log('Verified ranks',sites.map(s=>s.rank));
}
new Function('require','process','verify',src)(require,process,verify);
