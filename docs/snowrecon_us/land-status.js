import cards from './land-screen.js';

export const resort = 'operating resort or private club land';
export const unchecked = 'owner not checked';
const clubLots = new Set(['25033610101010000','25033611101010000','25033614101010000']);
const index = new Map(Object.entries(cards).map(([tab,rows]) =>
  [tab,new Map(rows.map(([id,land_status,built_on]) => [id,{land_status,built_on}]))]));

// The Western renderer is also used by separate regional tabs.
const westernTabs = {NV:'nevada',RICH:'rich',TRK:'truckee',HG:'wy-sweep',D2:'base-usfs',NVA:'nvca-assemblies',R2:'r2-shadow'};

export function resortLast(a,b) {
  return Number(a.land_status===resort) - Number(b.land_status===resort);
}

// Keep the source shards and individual terrain gates intact. A partial overlap
// does not establish resort use, and a layout finding need not cover every lot.
export function screenLand(tab,v) {
  const id = v.snowrecon_id || v.id;
  if (tab==='west-us') tab = westernTabs[id?.split('-')[0]] || tab;
  const record = index.get(tab)?.get(id);
  const lots = typeof v.parcel==='string' ? v.parcel.split(/\s*\+\s*/) :
    (v.ids || v.parcels || []).filter(lot => typeof lot==='string');
  const status = lots.some(lot => clubLots.has(lot)) ? resort : record?.land_status ?? unchecked;
  v.land_status = status;
  if (record) v.built_on = record.built_on;
  if (lots.length) {
    v.parcel_land_status = Object.fromEntries(lots.map(lot => [lot,
      clubLots.has(lot) ? resort : status===resort && lots.length>1 ? unchecked : status]));
  }
  const tier = v.tier ?? v.calibration?.tier;
  if (status===resort || (status===unchecked && (tier==='pass' || v.passed))) {
    v.tier = status===resort ? 'Not a lead' : 'Owner not checked';
    v.passed = false;
    if (v.calibration) v.calibration = {...v.calibration,tier:v.tier};
  }
  return v;
}

export function landNotice(status) {
  if (status===resort) return '<div class="snow-metrics" style="color:#ff8080">Not a lead: this is already private ski-club or resort land</div>';
  if (status===unchecked) return '<div class="snow-metrics">Owner not checked</div>';
  return '';
}
