// Tax tiers: Top List (tax-advantaged countries) vs Secondary (higher-tax).
// Data: tax_tiers.json, built by scripts/tax_tiers.py from countries.json.
// index.html calls:
//   await TaxTiers.ready                          before the first render
//   TaxTiers.bind(render)                         at the end of startup, once `state`
//                                                 exists (the selector is disabled until then)
//   TaxTiers.pass(row, state)                     inside filt()
//   TaxTiers.note(state)                          appended to the list counter
//   TaxTiers.badge(row.cf)                        in the detail panel
// The choice is remembered per browser. SnowRecon decks and region tabs ignore
// it (they are single-country views on purpose).
(function(){
  const KEY = 'tax_tier_v1';
  const MODES = { top:'⭐ Top List (tax-advantaged)', secondary:'Secondary (higher-tax)', all:'All listings' };
  let tiers = null;   // {country: {tier, reasons, ...}}; null = file missing, filter off
  let mode = 'top';
  try { const m = localStorage.getItem(KEY); if (MODES[m]) mode = m; } catch (e) {}

  const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  // countries missing from the file are Tier 2 ("unrated - needs review"), as in tax_tiers.py
  const info = cf => (tiers && tiers[cf]) || {tier:2, reasons:['unrated - needs review']};
  const tierOf = cf => info(cf).tier;
  const exempt = st => !!st && ((st.hunt||'').startsWith('snowrecon') || !!st.region);

  const ready = fetch('tax_tiers.json', {cache:'no-cache'})
    .then(r => r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)))
    .then(d => {
      tiers = d.countries || {};
      // show the remembered choice while the selector waits (disabled) for bind()
      const sel = document.getElementById('taxTier'); if (sel) sel.value = mode;
    })
    .catch(e => { console.warn('tax_tiers.json not loaded, tier filter off:', e.message); });

  function bind(render){
    const sel = document.getElementById('taxTier');
    if (!sel) return;
    if (!tiers){ sel.value = 'all'; sel.disabled = true; sel.title = 'tax_tiers.json did not load'; return; }
    sel.value = mode;
    sel.disabled = false;
    sel.onchange = () => {
      mode = MODES[sel.value] ? sel.value : 'top';
      try { localStorage.setItem(KEY, mode); } catch (e) {}
      render();
    };
  }

  function pass(r, st){
    if (!tiers || mode === 'all' || exempt(st)) return true;
    return tierOf(r.cf) === (mode === 'top' ? 1 : 2);
  }

  function note(st){
    if (!tiers || mode === 'all') return '';
    if (exempt(st)) return ' · tax tier filter off in this view';
    return mode === 'top' ? ' · ⭐ Top List: tax-advantaged countries only (Tax → All to see the rest)'
                          : ' · Secondary: higher-tax countries only';
  }

  function badge(cf){
    if (!tiers) return '';
    const e = info(cf), t = e.tier;
    const why = (e.reasons||[]).join('; ');
    const style = t === 1 ? 'background:#0f2a1a;color:#7ce8a8;border-color:#1e6a40'
                          : 'background:#2a2515;color:#ffd166;border-color:#7a5020';
    return `<div class="detail-flag" style="${style}" title="${esc(cf + ': Tier ' + t + ' - ' + why)}">`
      + `${t === 1 ? '⭐' : '◦'} <b>Tier ${t}</b> ${esc(cf)} · ${esc(why)}</div>`;
  }

  window.TaxTiers = { ready, bind, pass, note, badge, tierOf, info, MODES,
    get mode(){ return mode; } };
})();
