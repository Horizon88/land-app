// Diagnostic site groups use separate decision IDs. Source R0 cards stay intact.
export function register(load, base, catalog, metrics, blocker, context) {
  const id = 'base-usfs';
  let request;
  async function readSites() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const {rows} = await readJSON('snowrecon_us/base-usfs/index.json');
    const cards = rows.filter(v => v.parcels.length < 10)
      .sort((a,b) => a.parcels.length - b.parcels.length);
    cards.forEach(({geometry, neighbors, ...v}, i) => {
      const key = v.snowrecon_id;
      Object.assign(v, {deck:'west-us', deck_rank:i+1, usfs_adjacent:v.contact_m>0,
        return_15_25_m:v.ski_route?.vertical_m ?? null, capacity_days:v.days_without_refill,
        calibration:{tier:v.tier, gates:{capacity:{value:null}}}});
      snowValues.set(key, v);
      westRows.push({...westernListing(v), westGeometry:geometry, westNeighbors:neighbors,
        studyRoutes:{ski:(v.ski_route || v.detached_approach).polyline, road:v.road_route.polyline},
        usfsDiagnostic:true});
    });
  }
  function plots(tab) {
    if (tab === id) return base('west-us').filter(r => r.usfsDiagnostic);
    if (tab === 'west-us') return base(tab).filter(r => !r.usfsDiagnostic);
    return base(tab);
  }
  function tabs() {
    return [...catalog(), {id, label:'USFS base study', rows:plots(id)}];
  }
  function status(r,v,gates) {
    return r.usfsDiagnostic ? v.parcels.length+' lots · USFS shadow · '+v.verdict+' · permit required' : blocker(r,v,gates);
  }
  function details(r) {
    if (!r.usfsDiagnostic) return metrics(r);
    const v = context().snowValues.get(r.snowrecon_id);
    const leg = route => route.length_m.toFixed(1)+' m long · '+Math.abs(route.vertical_m).toFixed(2)+' m '+(route.vertical_m<0?'climb':'drop')+' · '+route.grade_pct.toFixed(1)+'% net grade';
    return `<div class="snow-metrics" id="baseStudy">
      <strong>${v.area} · ${v.parcels.length} lots · ${v.control?'Madison control':'USFS base study'} · ${v.verdict}</strong>
      <div>Diagnostic only · ${v.dem} · R0 floor ${v.floor_m.toFixed(2)} m</div>
      ${v.ski_route ? '<div>Teal · 15–25° modeled return · '+leg(v.ski_route)+'</div><div>Raster connection only · mapped gap '+v.usfs_gap_m.toFixed(2)+' m · crossing unverified</div>' :
        '<div>USFS gap '+v.usfs_gap_m.toFixed(2)+' m · no connected return. Teal shows a separate public approach · '+leg(v.detached_approach)+'</div>'}
      <div>Dashed yellow · private approach to road · ${leg(v.road_route)}</div>
      <div>${v.reachable_public_ac.toFixed(2)} reachable public acres of ${v.public_ski_ac.toFixed(2)} · ${v.days_without_refill.toFixed(3)} days without refill</div>
      <div>Private return ${v.private_return_m.toFixed(2)} m · public edge return ${v.public_return_m.toFixed(2)} m</div>
      <div>Connected public vertical above floor ${v.public_vert_above_floor_m.toFixed(2)} m · longest &gt;35° run ${v.steep_run_m.toFixed(1)} m</div>
      <div>USFS contact within 10 m · ${v.contact_m.toFixed(1)} m · winter access and OSV designation unknown.</div>
      <div>Commercial use needs a USFS outfitter-guide special-use permit.</div>
      <details><summary>${v.parcels.length} parcels · ${r.ac} ac</summary>${v.parcels.join(' · ')}</details>
      <a href="snowrecon_us/base-usfs/index.json">Route evidence and sources</a></div>`;
  }
  return [() => Promise.allSettled([load(), request ||= readSites()]), plots, tabs, details, status];
}
