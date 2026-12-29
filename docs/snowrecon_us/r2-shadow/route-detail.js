// This companion is advisory. Never copy a scenario outcome into a plot decision.
export async function routeDetails(readJSON) {
  const payload = await readJSON('../data/snowrecon_us_r2_route_detail.json');
  if (!payload.diagnostic || !payload.shadow_only) throw Error('Expected diagnostic routes');
  return new Map(payload.rows.filter(r => r.shadow_only).map(r => [r.id, r]));
}

export function routeLine(r) {
  if (!r) return '';
  const number = x => Number.isFinite(x) ? x.toFixed(2) : 'unknown';
  const delta = x => (x > 0 ? '+' : '') + number(x);
  const vehicle = route => route ? number(route.km) + ' km' : 'no feasible path';
  const ret = r.return_line;
  const vertical = ret ? ret.vertical_m+' m' : 'no qualifying path';
  const note = r.shortfall ? ' · '+(r.shortfall.gate==='intermediate'?'return':'vertical')+
    ' '+r.shortfall.value+' m — '+Math.abs(r.shortfall.margin)+' m under '+r.shortfall.threshold+' m' : '';
  const labels = {intermediate:'return',floor:'vertical above floor',vertical:'relief',steep:'steep run',capacity:'capacity',transport:'cat route',road:'road'};
  const misses = r.failed.map(key=>labels[key]).join(', ');
  const outcome = r.shadow_verdict==='pass' ? 'still clears the shadow screen' :
    r.shadow_verdict==='discretion' ? 'discretion only' : 'falls short ('+misses+')';
  return `<div class="r2-route-detail" style="overflow-wrap:anywhere">
    <strong>${r.dem==='1m'?'Lidar':'10 m'} check</strong> · return ${vertical} (Δ ${delta(r.return_delta_m)} m) · steep run ${number(r.steep_max_run_m)} m · cat route ${vehicle(r.cat)}
    <div>R2 scenario · ${outcome}${note}. The route method also changed.</div>
    <details><summary>Route grades and transport</summary>
      <div>${r.vert_above_floor_m} m above the R2 floor · ${number(r.days_without_refill)} days</div>
      ${ret?'<div>Return · '+number(ret.length_m)+' m long · '+number(ret.mean_deg)+'° mean · '+number(ret.max_deg)+'° max</div>':''}
      <div>${number(r.pct_35p)}% above 35° · ${r.steep_on_return==null?'no return':r.steep_on_return?'steep terrain intersects return':'no steep crossing'}</div>
      <div>Tracked route · ${vehicle(r.tracked)} · T-bar chord · ${r.tbar.feasible?'feasible':'fails screen'}</div>
      ${ret && r.cat?'<div>Teal return · dashed yellow cat route. The modeled base is the foot of the return. Access is unverified.</div>':''}
      <a download="${r.id}.json" href="data:application/json;charset=utf-8,${encodeURIComponent(JSON.stringify(r))}">Download paths and grade profiles</a>
    </details></div>`;
}
