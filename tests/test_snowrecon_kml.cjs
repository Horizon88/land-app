const test = require('node:test');
const assert = require('node:assert/strict');
const {plotKml, bindEarth} = require('../docs/snowrecon_kml.js');
const {lots} = require('../docs/snowrecon_us/sweetgrass/sweetgrass.json');

test('export only coordinates, closing rings and preserving holes and multipart lots', () => {
  const open = lots.base.geometry.coordinates[0].slice(0,-1);
  const polygon = {type:'Polygon',coordinates:[open,open],properties:{notes:'private'}};
  const multi = {type:'MultiPolygon',coordinates:[lots.east.geometry.coordinates,lots.west.geometry.coordinates]};
  const xml = plotKml([polygon,{type:'GeometryCollection',geometries:[multi]}]);
  assert.doesNotMatch(xml,/private|properties|notes/);
  assert.equal(xml.match(/<Placemark>/g).length,2);
  assert.equal(xml.match(/<Polygon>/g).length,3);
  assert.equal(xml.match(/<innerBoundaryIs>/g).length,1);
  for (const [,pairs] of xml.matchAll(/<coordinates>(.*?)<\/coordinates>/g)) {
    const points = pairs.split(' ');
    assert.equal(points[0],points.at(-1));
  }
  assert.equal(open.length,lots.base.geometry.coordinates[0].length-1);
});

test('missing or invalid boundaries disable download with a visible reason', async () => {
  for (const shapes of [[],[lots.base.geometry,null],[{type:'Point'}],
    [{type:'Polygon',coordinates:[[[NaN,0],...lots.base.geometry.coordinates[0]]]}]]) {
    const button = {};
    let reason;
    await bindEarth({querySelector:()=>button,addEventListener(){},append:text=>reason=text},'test',shapes);
    assert.equal(button.disabled,true);
    assert.match(reason,/boundaries unavailable/);
  }
});

test('the violet Sweet Grass ascent meets the recorded return, separate from the summit route', () => {
  const {rows} = require('../docs/snowrecon_us/sweetgrass/sweetgrass.json');
  const row = rows['base-north-west'];
  const xml = require('node:fs').readFileSync(require.resolve('../docs/snowrecon_us/sweetgrass/sweetgrass.kml'),'utf8');
  const folder = xml.split('<Folder id="base-north-west">')[1].split('</Folder>')[0];
  const lines = new Map([...folder.matchAll(/<styleUrl>#([^<]+)<\/styleUrl>\s*<LineString>[\s\S]*?<coordinates>([^<]+)<\/coordinates>/g)]
    .map(([,style,coords]) => [style,coords.trim().split(/\s+/).map(pair=>pair.split(',').map(Number))]));
  assert.match(xml,/<Style id="loop-cat">\s*<LineStyle>\s*<color>ffff83a2<\/color>/);
  assert.deepEqual(lines.get('loop-cat'),row.loop_cat.polyline);
  assert.deepEqual(lines.get('cat'),row.cat.polyline);
  assert.deepEqual(lines.get('return'),row.return_line.polyline);
  assert.deepEqual(lines.get('loop-cat').at(-1),lines.get('return')[0]);
});

test('a failed Sweet Grass fetch explains the download failure', async t => {
  t.mock.method(globalThis,'fetch',async () => ({ok:false}));
  const button = {};
  const reason = await new Promise(resolve => {
    bindEarth({querySelector:()=>button,addEventListener(){},append:resolve},
      'MT-4794AFC2C63919B1',[lots.base.geometry]);
  });
  assert.equal(button.disabled,true);
  assert.match(reason,/Sweet Grass KML could not be loaded/);
});
