// Use the same listing identity, map, pins and decision storage as Western plots.
export function register(load, base, catalog, verdict, context) {
  const id = 'pnw-assemblies';
  async function add() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const {rows} = await readJSON('snowrecon_us/pnw-assemblies/index.json');
    rows.forEach(({geometry, neighbors, parcels, ...v}, index) => {
      v.deck_rank = index + 1;
      snowValues.set(v.snowrecon_id, v);
      westRows.push({...westernListing(v), pnwAssembly:true, westGeometry:geometry,
        westNeighbors:{type:'GeometryCollection', geometries:[neighbors,
          ...parcels.map(g => ({type:'MultiLineString', coordinates:g.coordinates}))]}});
    });
  }
  function plots(tab) {
    if (tab === id) return base('west-us').filter(r => r.pnwAssembly);
    if (tab === 'west-us') return base(tab).filter(r => !r.pnwAssembly);
    return base(tab);
  }
  function tabs() {
    return [...catalog(), {id, label:'PNW assemblies', rows:plots(id)}];
  }
  function result(row) {
    const panel = verdict(row);
    if (!row.pnwAssembly) return panel;
    const v = context().snowValues.get(row.snowrecon_id);
    const gap = v.calibration.shortfall;
    const detail = gap ? ' · '+(-gap.margin)+' m under '+gap.threshold+' m ('+gap.gate+')' : '';
    return panel + '<div id="pnwResult" style="overflow-wrap:anywhere;padding:6px 10px;font-size:13px">'+
      '<b>'+v.tier.toUpperCase()+' · '+v.county+' · '+v.parcel.split('+').join(' + ')+'</b><br>'+
      v.vert_above_snowline_m+' m above floor · '+v.return_15_25_m+' m return'+detail+
      ' · <a href="snowrecon_us/pnw-assemblies/index.html">Snow evidence</a></div>';
  }
  return [() => Promise.allSettled([load(),add()]), plots, tabs, result];
}
