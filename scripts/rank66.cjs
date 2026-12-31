const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const sha='b9b95575b187de49da99604a61e1e814f9c156b5';
const src=execFileSync('git',['show',sha+':scripts/snowrecon_top5_rank.cjs']).toString()
  .replace(/^const sha=.*$/m, 'const sha="'+sha+'";').replace('.slice(0,5)', '.slice(0,400)')
  .replace('lots:o.labels','lat:o.r.lat,lon:o.r.lon,lots:o.labels');
const path='data/snowrecon_us_close66/replay.json';
new Function('require','console',src)(require,{error:console.error,log(text){
  const sites=JSON.parse(text).sites.filter(s=>s.rank>=331 && (s.rank===350 || /(^|-)(MT|UT)(-|$)|^SWMT-/.test(s.id)));
  assert.equal(sites.length,30);
  if(process.argv.includes('--write')) fs.writeFileSync(path,JSON.stringify({sha,sites},null,2)+'\n');
  else assert.deepEqual(JSON.parse(fs.readFileSync(path)),{sha,sites});
}});
