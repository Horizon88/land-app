// Run #461's ranking against the planner's Git tree, changing only the output limit.
const {execFileSync}=require('node:child_process');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
 .replace(/const sha=.*;/,"const sha='"+sha+"';")
 .replaceAll('../docs/','./docs/').replace('.slice(0,5);','.slice(0,400);')
 .replace("if(process.argv.includes('--check'))","if(false)");
const out=JSON.parse(execFileSync(process.execPath,['-e',src],{cwd:require('node:path').resolve(__dirname,'..'),timeout:180000,encoding:'utf8'}));
const result={sha,sites:out.sites.filter(r=>[331,332,333,334,335,336,339,340,344,345,347,348,351,352,353,354,358,359,360,361,362,363,366,367,368,369,374,376,382,383,384,387,390,393,394,395,397,399,400].includes(r.rank))};
if(process.argv.includes('--check'))require('node:assert/strict').deepEqual(result,require('../data/snowrecon_us_rank66/ranking.json'));
else console.log(JSON.stringify(result));
