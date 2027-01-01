// Project only the public footprint + lot keys of the unchanged #461 replay.
const {execFileSync}=require('node:child_process');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
 .replace(/^const sha=.*$/m,'const sha="'+sha+'";')
 .replace('.slice(0,5)', '.slice(0,560)')
 .replace('score:o.total,tab:', 'geometry:o.r.geometry,state:o.r.state,area:o.r.area,tab:');
new Function('require','console',src)(require,{error:console.error,log(s){
 const rows=JSON.parse(s).sites;
 if(rows.length!==560)throw Error('Incomplete replay');
 console.log(JSON.stringify(rows));
}});
