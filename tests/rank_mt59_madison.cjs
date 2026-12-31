// #489/#494 are integrated separately. Exercise their pinned statuses with this branch's sorter.
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const {prior_commit}=require('../data/snowrecon_us_rank_mt59/layouts.json');
const updates=require('../docs/snowrecon_us/rank-mt59.json');
(async()=>{
  const {lands,option}=await import('../docs/snowrecon_lands.js');
  const file=execFileSync('git',['show',prior_commit+':docs/snowrecon_us/land-screen.js']);
  const {default:screen}=await import('data:text/javascript;base64,'+file.toString('base64'));
  const options=screen.clearwater.map(([snowrecon_id,land_status,built_on])=>{
    const row={snowrecon_id,land_status,built_on,deck:'clearwater'};
    return option(row,row);
  });
  const matched=options.filter(o=>o.r.snowrecon_id.includes('25042620101010000'));
  assert.equal(matched.length,10);
  assert.ok(matched.every(o=>o.blocked && !(o.r.snowrecon_id in updates)));
  const groups=lands(options.reverse());
  for(const order of [groups.map(g=>g[0]),...groups]){
    const first=order.findIndex(o=>matched.includes(o));
    if(first>=0)assert.ok(order.slice(first).every(o=>o.blocked));
  }
  console.log('Ten pinned Madison exclusions remain blocked and sort last.');
})().catch(e=>{console.error(e);process.exitCode=1;});
