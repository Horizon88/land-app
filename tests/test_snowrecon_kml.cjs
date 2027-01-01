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
