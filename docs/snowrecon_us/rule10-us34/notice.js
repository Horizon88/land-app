import cards from './cards.js';

export function rule10Notice(id,escape) {
  const card=cards[id];
  if(!card) return '';
  const rows=Object.entries(card.lots);
  const distance=Math.min(...rows.map(([,r])=>r.ski.distance_m));
  const issues=[...new Set(rows.flatMap(([,r])=>[...r.triggers,...r.unresolved]))];
  const lines=rows.map(([lot,r])=>{
    const {assessor:a,community:c,subdivision:s}=r;
    const values=a.account_assessments_usd??[a.assessed_value_usd];
    const amounts=values.map(v=>v==null?'unknown':'$'+v.toLocaleString('en-US')).join(' and ');
    const zones=c.zone_codes?.join(', ')||'unverified';
    const f=r.flags;
    const built=f.built_on==='present'?'Built-on flag · '+f.positive_fields.join(', '):'No mapped building evidence';
    const flag=f.assessment_review?' · '+f.assessment_review:'';
    const ratio=f.ratio==null?'class median unavailable':
      (f.high_assessed_value?'High value · ':'')+f.ratio+'× county class median per hectare';
    const split=f.land_market_value==null?'':' · land market value $'+f.land_market_value.toLocaleString('en-US')+
      ' · improvements $'+f.improvements.RMV_Impr.toLocaleString('en-US');
    const photo=r.naip?`<br><a href="snowrecon_us/rule10-us34/${lot}.png" target="_blank" rel="noopener">NAIP ${escape(r.naip.acquired.slice(0,10))}</a> · footprint ${escape(r.naip.footprint_visible_on_NAIP)} · needs field check`:'';
    return '<p>'+escape(lot+flag+' · '+a.owner_class+' · '+built+' · '+f.footprint_m2+' m² footprint · assessed '+amounts+
      split+' · '+ratio+' · zoning '+zones+' · '+s.under_2ha+' of '+s.within_500m+' nearby lots under 2 ha')+photo+'</p>';
  }).join('');
  const builtCount=rows.filter(([,r])=>r.flags.built_on==='present').length;
  const reviewCount=rows.filter(([,r])=>r.flags.assessment_review||r.flags.high_assessed_value===true).length;
  return `<details class="snow-metrics" data-rule10-us34="${id}">
    <summary>Resort or club check · ${escape(card.outcome)} · ${rows.length} lots · ${builtCount} built-on flags · ${reviewCount} assessment reviews</summary>
    <p>${escape(issues.join(' · '))}</p>
    <p>Nearest mapped winter sports boundary across these lots · ${(distance/1000).toFixed(2)} km.
    OpenStreetMap only, ${card.sources.osm_as_of.slice(0,10)}. Affiliations remain unverified. Footprints are map detections, subject to field confirmation.</p>
    <a href="snowrecon_us/rule10-us34/lookup.md" target="_blank" rel="noopener">Manual registry checklist</a>
    ${lines}</details>`;
}
