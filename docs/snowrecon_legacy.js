// Old links used either ?plot=ID or #ID?layers=..., sometimes on a shared page.
(() => {
  const url=new URL(location.href);
  const [hash,options]=url.hash.slice(1).split('?');
  const params=url.searchParams;
  if(params.has('evidence')) return;
  let tab=document.currentScript.dataset.deck;
  if(tab==='swmt') tab=params.get('deck')||tab;
  if(tab==='colorado' && params.get('region')==='mt') tab='central-mt';
  if(tab==='warners-east-cascades' && ['snowrecon-central-cascades','snowrecon-wa-west'].includes(hash))
    tab=hash.slice('snowrecon-'.length);
  if(hash && !hash.startsWith('snowrecon-')) params.set('plot',decodeURIComponent(hash));
  params.delete('deck');
  params.delete('region');
  const target=new URL('index.html',document.currentScript.src);
  target.search=url.search;
  target.hash='snowrecon-'+tab+(options?'?'+options:'');
  location.replace(target);
})();
