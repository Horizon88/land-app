// Only numeric WGS84 pairs cross the export boundary. Never serialize card metadata.
function boundary(points, outer) {
  if (!Array.isArray(points) || points.length < 3 || !points.every(p =>
    Array.isArray(p) && Number.isFinite(p[0]) && Math.abs(p[0]) <= 180 &&
    Number.isFinite(p[1]) && Math.abs(p[1]) <= 90)) return null;
  const ring = points.map(([x,y]) => [x,y]);
  const [x,y] = ring[0], last = ring.at(-1);
  if (last[0] !== x || last[1] !== y) ring.push(ring[0]);
  let area = 0;
  for (let i=1; i<ring.length; i++) {
    const [a,b] = ring[i-1], [c,d] = ring[i];
    area += (a-x)*(d-y) - (b-y)*(c-x);
  }
  if (!area) return null;
  if ((area > 0) !== outer) ring.reverse();
  const tag = outer ? 'outerBoundaryIs' : 'innerBoundaryIs';
  return `<${tag}><LinearRing><coordinates>${ring.join(' ')}</coordinates></LinearRing></${tag}>`;
}

function geometry(g) {
  if (g?.type === 'Polygon' && Array.isArray(g.coordinates)) {
    const rings = g.coordinates.map((points,i) => boundary(points,i === 0));
    if (!rings.length || rings.includes(null)) return null;
    return `<Polygon><altitudeMode>clampToGround</altitudeMode>${rings.join('')}</Polygon>`;
  }
  const parts = g?.type === 'GeometryCollection' ? g.geometries :
    g?.type === 'MultiPolygon' && Array.isArray(g.coordinates)
      ? g.coordinates.map(coordinates => ({type:'Polygon',coordinates})) : null;
  if (!Array.isArray(parts) || !parts.length) return null;
  const shapes = parts.map(geometry);
  return shapes.includes(null) ? null : `<MultiGeometry>${shapes.join('')}</MultiGeometry>`;
}

export function plotKml(lots, searchOnly = false) {
  const shapes = lots.map(geometry);
  if (!shapes.length || shapes.includes(null)) return null;
  return `<?xml version="1.0" encoding="UTF-8"?>
<kml xmlns="http://www.opengis.net/kml/2.2"><Document>
<name>SnowRecon ${searchOnly ? 'search area' : 'selected plots'}</name>
<Style id="plot"><LineStyle><color>ffeed322</color><width>3</width></LineStyle>
<PolyStyle><color>3315ccfa</color></PolyStyle></Style>
${shapes.map((shape,i) => `<Placemark><name>${searchOnly ? 'Search area' : 'Plot'} ${i+1}</name><styleUrl>#plot</styleUrl>${shape}</Placemark>`).join('\n')}
</Document></kml>`;
}

const sitePath = 'snowrecon_us/sweetgrass/sweetgrass.kml';
const layouts = new Map([
  ['MB-40111708101010000-40111709101010000', 'base-east'],
  ['MT-4794AFC2C63919B1', 'base-north-west']
]);

// The terrain viewer clips some Sweet Grass lots. Use the full cadastral
// polygons from the bundled KML, keeping just the selected layout and routes.
function sweetGrassLayout(source, layout) {
  const doc = new DOMParser().parseFromString(source, 'application/xml');
  const folder = doc.querySelector('Folder[id="' + layout + '"]');
  if (!folder?.querySelector('Polygon')) return null;
  for (const item of doc.querySelectorAll('Document > Folder, Document > Placemark')) {
    if (item !== folder) item.remove();
  }
  doc.querySelector('Document > name').textContent = 'Sweet Grass · ' + folder.querySelector('name').textContent;
  doc.querySelector('Document > description').remove();
  return new XMLSerializer().serializeToString(doc);
}

function downloadKml(slot, xml, filename) {
  const file = new Blob([xml], {type:'application/vnd.google-earth.kml+xml'});
  const link = document.createElement('a');
  link.href = URL.createObjectURL(file);
  link.download = filename;
  slot.append(link);
  link.click();
  link.remove();
  // Safari can consume the blob after the tap handler returns.
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

export function bindEarth(slot, id, lots) {
  const button = slot.querySelector('button');
  for (const event of ['touchstart','pointerdown','click']) {
    slot.addEventListener(event, e => e.stopPropagation());
  }
  button.disabled = true;
  if (lots.length) {
    prepareDownload(slot, button, id, plotKml(lots));
    return;
  }
  // Land options can be cached before the map resolves the selected outline.
  // Keep the callback scoped to this card, including after a fast swipe.
  slot.append(' Complete plot boundaries unavailable.');
  return (geometry, searchOnly) => {
    slot.replaceChildren(button);
    prepareDownload(slot, button, id, plotKml([geometry], searchOnly));
  };
}

async function prepareDownload(slot, button, id, xml) {
  const layout = layouts.get(id);
  if (layout && xml) {
    try {
      const response = await fetch(sitePath);
      const source = response.ok && await response.text();
      xml = source && sweetGrassLayout(source, layout);
      if (xml) {
        const site = document.createElement('button');
        site.type = 'button';
        site.className = 'btn';
        site.textContent = 'Both layouts + routes';
        site.onclick = () => downloadKml(slot, source, 'sweetgrass.kml');
        slot.append(site);
      }
    } catch {
      xml = null;
    }
    if (!xml) {
      slot.append(' Sweet Grass KML could not be loaded. Reload to retry.');
      return;
    }
  }
  if (!xml) {
    slot.append(' Complete plot boundaries unavailable.');
    return;
  }
  button.disabled = false;
  const filename = /^[A-Za-z0-9_-]+$/.test(id) ? `snowrecon-${id}.kml` : 'snowrecon.kml';
  button.onclick = () => downloadKml(slot, xml, filename);
}
