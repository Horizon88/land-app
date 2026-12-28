// Temporary adapter for the Western pilot until the shared deck registry lands.
// Reuse its listing, planner, map and saved-plot paths. Only the tab is separate.
export function register(load, base, catalog, metrics, land, context) {
  const isNV = row => row.nevada != null;
  async function loadDecks() {
    const {readJSON, westernListing, westRows, snowValues} = context();
    const nevada = readJSON('nevada/index.json').then(({rows}) => {
      for (const {geometry, ...v} of rows) {
        const calibration = {
          tier:v.tier, n:v.floor_stations, floor_m:v.floor_m, se_m:v.se_m,
          gates:{
            capacity:{value:v.private_days, threshold:3, pass:v.gates.capacity},
            floor:{value:v.vert_above_snowline_m, threshold:150,
              margin:v.vert_above_snowline_m==null?null:v.vert_above_snowline_m-150}
          }
        };
        const data = {...v, calibration, deck:'west-us'};
        snowValues.set(v.snowrecon_id, data);
        westRows.push({...westernListing(data), westGeometry:geometry, nevada:v});
      }
    });
    await Promise.allSettled([load(), nevada]);
  }
  function plots(tab) {
    if (tab === 'nevada') return base('west-us').filter(isNV);
    if (tab === 'west-us') return base(tab).filter(r => !isNV(r));
    return base(tab);
  }
  function tabs() {
    const result = catalog();
    result.splice(result.findIndex(t => t.id === 'west-us'), 0,
      {id:'nevada', label:'Nevada mountains', rows:plots('nevada')});
    return result;
  }
  function shortfallNote(v) {
    if (!['discretion','unverified'].includes(v.tier)) return '';
    const missed = Object.keys(v.gates).find(k => v.gates[k] === false);
    if (!missed) return '';
    const [label, value] = {
      intermediate:['return',v.return_15_25_m],
      vertical:['relief',v.drop],
      floor:['above-floor vertical',v.vert_above_snowline_m]
    }[missed];
    const digits = (String(value).split('.')[1] || '').length;
    const shortfall = (150-value).toFixed(digits);
    const reason = v.tier === 'discretion' ? 'included by discretion' : 'still unverified';
    return `<div>${label} ${value} m — ${shortfall} m under 150 m, ${reason}</div>`;
  }
  function evidence(row) {
    const v = row.nevada;
    if (!v) return metrics(row);
    const days = v.private_days == null ? 'unverified' : v.private_days.toFixed(2)+' days';
    const edge = [v.usfs_adjacent && 'USFS', v.blm_adjacent && 'BLM'].filter(Boolean).join(' + ');
    const badge = text => `<strong class="snow-flag">${text}</strong>`;
    const header = `<div class="snow-metrics">${badge(v.passed ? 'TERRAIN PASS' : v.tier.toUpperCase())}
      ${v.binding_gate ? ' · Binding gate '+v.binding_gate : ''}
      ${shortfallNote(v)}
      <div>4 riders above snow line · ${days} · 3-day minimum</div>
      <div>${edge ? edge+' within 50 m · ' : ''}Storm station ${v.station_km} km away</div>
      <div>Tracked SxS ${v.tracked.feasible?'✓':'✗'} · T-bar ${v.lift?'✓':'✗'} · top 150 m snow test</div>
      <small>The planner also checks T-bar feasibility and land restrictions. Title, access and permits remain unverified.</small></div>`;
    return header + metrics(row).replace('Pilot estimates','Pilot estimates · '+v.pilot_capacity_days+' days for 12 riders, whole site');
  }
  function publicLand(v) {
    if (v.deck === 'west-us' && v.snowrecon_id?.startsWith('NV-'))
      return 'PAD-US fee overlap ≤1%. Private status, restrictions, winter access and permits unverified.';
    return land(v);
  }
  return [loadDecks, plots, tabs, evidence, publicLand];
}
