// Run #461's ranking against the planner's Git tree, changing only the output limit.
const {execFileSync}=require('node:child_process');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
 .replace(/const sha=.*;/,"const sha='"+sha+"';")
 .replaceAll('../docs/','./docs/').replace('.slice(0,5);','.slice(0,330);')
 .replace("if(process.argv.includes('--check'))","if(false)");
const out=JSON.parse(execFileSync(process.execPath,['-e',src],{cwd:require('node:path').resolve(__dirname,'..'),timeout:180000,encoding:'utf8'}));
const result={sha,sites:out.sites.filter(r=>[262,263,266,268,269,272,273,274,275,277,280,281,284,287,288,289,291,292,293,295,296,301,302,303,306,311,312,313,317,318,320,322,323,325,328,329,330].includes(r.rank))};
if(process.argv.includes('--check'))require('node:assert/strict').deepEqual(result,require('../data/snowrecon_us_rank64/ranking.json'));
else console.log(JSON.stringify(result));
