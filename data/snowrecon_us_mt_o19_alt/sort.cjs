const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const {option,lands}=require('../../docs/snowrecon_lands.js');
const {pin}=require('./rule10.json');
const fixture=execFileSync('git',['show',pin+':docs/snowrecon_us/land-screen.js'],{encoding:'utf8'});
const review=require('../../docs/snowrecon_us/sweetgrass-rule10/review.json');
const benchmark=review.roles.benchmark;
const trio=Object.keys(review.layouts[benchmark].lots).sort();
assert.deepEqual(trio,['40111705101010000','40111707101010000','40111708101010000']);
const liked=option({cf:'USA',snowrecon_id:benchmark},{parcel:trio.join('+')});
const rows=fixture.split('\n').filter(line=>line.includes('25042620101010000')||line.includes('"MB-25033610101010000-25033611101010000-25033614101010000"'));
assert.equal(rows.length,11);
for(const line of rows){
 const [id,land_status]=JSON.parse(line.trim().replace(/,$/,''));
 const held=option({cf:'USA',snowrecon_id:id,land_status},{parcel:id.split('-').filter(x=>/^\d+$/.test(x)).join('+'),road_m:0});
 assert.equal(held.resort,'operating');
 assert.equal(lands([held,liked]).at(-1)[0].r.snowrecon_id,id);
}
