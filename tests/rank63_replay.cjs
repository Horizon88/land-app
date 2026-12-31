// Run #461's ranking against the planner's Git tree, changing only the output limit.
const {execFileSync}=require('node:child_process');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
 .replace(/const sha=.*;/,"const sha='"+sha+"';")
 .replaceAll('../docs/','./docs/').replace('.slice(0,5);','.slice(0,260);')
 .replace("if(process.argv.includes('--check'))","if(false)");
const out=JSON.parse(execFileSync(process.execPath,['-e',src],{cwd:require('node:path').resolve(__dirname,'..'),timeout:180000,encoding:'utf8'}));
const result={sha,sites:out.sites.filter(r=>[157,211,212,213,220,221,222,224,225,226,230,231,236,237,239,240,243,244,245,246,251,257,259,260].includes(r.rank))};
if(process.argv.includes('--check'))require('node:assert/strict').deepEqual(result,require('../data/snowrecon_us_rank63/ranking.json'));
else console.log(JSON.stringify(result));
