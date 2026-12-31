// Extend only the display cutoff of #461's frozen ranking harness.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const frozen=require('../docs/snowrecon_us/west67/rank.json');
assert.equal(frozen.sha,'b9b95575b187de49da99604a61e1e814f9c156b5');
const src=execFileSync('git',['show',frozen.sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
  .replace(/^const sha=.*$/m,`const sha='${frozen.sha}';`)
  .replace('slice(0,5)','slice(0,453)')
  .replace('console.log(JSON.stringify({sha,...result}))','verify(sha,result.sites)');
function verify(sha,rows){
  const sites=rows.filter(r=>[401,402,403,404,405,406,407,408,409,410,412,413,420,421,422,423,424,425,426,427,428,429,430,431,432,433,434,435,436,437,438,439,440,452,453].includes(r.rank));
  assert.deepEqual({sha,sites},frozen);
  console.log('Verified ranks',sites.map(s=>s.rank));
}
new Function('require','process','verify',src)(require,process,verify);
