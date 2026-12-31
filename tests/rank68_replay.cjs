// Run #461's ranking against the planner's Git tree, changing only the output limit.
const {execFileSync}=require('node:child_process');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs'],{encoding:'utf8'})
 .replace(/const sha=.*;/,"const sha='"+sha+"';")
 .replaceAll('../docs/','./docs/').replace('.slice(0,5);','.slice(0,520);')
 .replace("if(process.argv.includes('--check'))","if(false)");
const out=JSON.parse(execFileSync(process.execPath,['-e',src],{cwd:require('node:path').resolve(__dirname,'..'),timeout:180000,encoding:'utf8'}));
const result={sha,sites:out.sites.filter(r=>[441, 442, 443, 444, 446, 447, 449, 451, 454, 455, 456, 457, 458, 459, 461, 462, 464, 466, 467, 468, 469, 470, 472, 474, 475, 476, 477, 478, 483, 485, 488, 492, 493, 494, 496, 497, 498, 499, 500, 502, 505, 506, 509, 510, 511, 512, 513, 514, 515, 516, 517, 518, 519].includes(r.rank))};
if(process.argv.includes('--check'))require('node:assert/strict').deepEqual(result,require('../data/snowrecon_us_rank68/ranking.json'));
else console.log(JSON.stringify(result));
