const assert=require('node:assert/strict');
const {option,lands}=require('../docs/snowrecon_lands.js');
const fs=require('node:fs');
const rows=fs.readFileSync('docs/snowrecon_us/land-screen.js','utf8').split('\n')
  .filter(line=>line.includes('UT-WEBER-230120211--231280034')||line.includes('UT-WEBER-230440009--230440010')||line.includes('25042620101010000')||line.includes('MB-25033610101010000-25033611101010000-25033614101010000'))
  .map(line=>JSON.parse(line.trim().replace(/,$/,'')));
assert.equal(rows.length,13);
const parcel='40111705101010000+40111707101010000+40111708101010000';
const benchmark=option({cf:'USA',snowrecon_id:'MT-4794AFC2C63919B1'},{parcel});
for(const [id,land_status] of rows){
  const held=option({cf:'USA',snowrecon_id:id,land_status},{parcel:id.split('-').slice(1).join('+'),road_m:0});
  assert.equal(held.resort,'operating');
  assert.equal(lands([held,benchmark]).at(-1)[0].r.snowrecon_id,id);
}
