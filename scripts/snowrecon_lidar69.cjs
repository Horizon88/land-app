// Replay all post-560 ranks without re-sorting or changing grouping.
const {execFileSync}=require('node:child_process');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
 .replace(/^const sha=.*$/m,`const sha='${sha}';`)
 .replace('.slice(0,5)','')
 .replace('sites:rows.map((o,i)=>({rank:i+1,id:o.r.snowrecon_id,lots:o.labels,score:o.total,tab:snowCatalog().find(t=>t.rows.includes(o.r))?.id}))','sites:rows.map((o,i)=>({rank:i+1,id:o.r.snowrecon_id,state:o.r.state,tab:snowCatalog().find(t=>t.rows.includes(o.r))?.id,geometry:o.r.geometry})).slice(560)')
 .replace('console.log(JSON.stringify({sha,...result}))','console.log(JSON.stringify({sha,sites:result.sites}))');
new Function('require','process',src)(require,process);
