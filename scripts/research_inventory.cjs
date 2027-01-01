// Executed inside the offline Plot Swipe registry. Only numerical facts, vote
// identity and source tier accompany geometry. Never export listing text.
function facts(row, values, terrain) {
  const v = row.review || values || row.batch || row;
  const number = (...xs) => xs.find(Number.isFinite) ?? null;
  const count = (xs) => (Array.isArray(xs) && xs.length) || null;
  return {
    land_status: row.land_status,
    tier: v.tier || row.tier || (row.rejected ? "rejected" : null),
    lots: number(
      v.lot_count,
      count(row.edge?.lots),
      count(row.members),
      count(v.parcel_shapes),
      count(v.parcels),
      count(v.ids),
      count(row.parcels),
      typeof v.parcel === "string" && v.parcel
        ? v.parcel.split("+").length
        : null,
    ),
    area: number(row.m2, v.m2, v.area_m2, v.ha * 10000),
    vertical: number(
      row.edge?.cut?.relief_m,
      v.vertical_m,
      v.drop,
      v.relief,
      v.relief_m,
      row.relief_m,
      terrain?.relief_m,
    ),
    back: number(
      v.return_15_25_m,
      v.return_m,
      v.median,
      terrain?.return_15_25_m,
    ),
    vote: row.u,
  };
}

const fs = require("node:fs"),
  path = require("node:path"),
  assert = require("node:assert/strict");
const { chromium } = require("playwright");
async function inventory() {
  const docs = path.resolve(__dirname, "../docs");
  const html = fs.readFileSync(path.join(docs, "index.html"), "utf8").replace(
    "function snowCatalog(){",
    `
    window.researchInventory=async()=>{
      const facts=${facts.toString()};
      // The historical D0/D1 calibration must never consume its own CR-B output.
      if (${process.argv.includes("--original-screen")}) liveReturns=null;
      await ensureR2();
      for(const tab of ['decisions',...Object.keys(reviews.regions)]) await reviewDecks.ensure(tab);
      if (${process.argv.includes("--score-snapshot")}) {
        return snowCatalog().map(({id,rows})=>{
          const options=rows.map(rankedOption), groups=landRank.lands(options);
          return {id,options:options.map(o=>({
            id:o.r.snowrecon_id,labels:o.labels,crb:o.crb,category:landRank.category(o),searchOnly:!!o.searchOnly,wholeLots:o.r.surveyArea?.lots.length,score:o.searchOnly?null:o.total,blocked:o.blocked,fields:o.facts,sources:o.sources,
            survey:o.survey,ceiling:o.ceiling,concern:o.concern,steepReview:o.steepReview,
            landStatus:o.landStatus,routeDrop:o.routeDrop,country:o.r.cf,location:o.r.review?.town||o.r.review?.area||o.r.metrics?.municipality||
              snowValues.get(o.r.snowrecon_id)?.area||o.r.rg,hidden:!!o.r.rejected&&o.survey?.status!=='failed'
          })),groups:groups.map(g=>g.map(o=>o.r.snowrecon_id))};
        });
      }
      if (${process.argv.includes("--lands")} || ${process.argv.includes("--tabs")}) {
        const live={},audit={},groups={},lists={},report=[],leaders=[],validation=[],largest={};
        const liked=new Set(['HON-EDGE-01','MT-4794AFC2C63919B1','R93-1a6410910877']);
        for(const {id,label,rows} of snowCatalog()){
          const region=['honshu','b71-formerski'].includes(id)?'Honshu':reviews.country(id)==='Japan'?'Hokkaido':reviews.country(id);
          const before=rows.filter(r=>!r.rejected&&(!r.site||r.snowrecon_id===r.site.representative));
          const all=landRank.lands(rows.map(rankedOption));
          const shown=all.filter(g=>!g.every(hiddenRejection));
          audit[id]=[0,0,0,0,0];
          for(const [o] of shown) audit[id][landRank.priority(o)]++;
          for(const o of all.flat()){
            live[id+':'+o.r.snowrecon_id]=[landRank.priority(o),landRank.category(o),o.total,o.facts.vertical??null,o.facts.back??null,!!o.crb?.bound];
          }
          const rendered=snowDeck(id).map(r=>landOf.get(r)[0]);
          if(rendered.some((o,i)=>i && landRank.compare(rendered[i-1],o)>0))
            throw Error('Rendered order in '+id);
          if(all.flat().length!==rows.length) throw Error('Lost option in '+id);
          for(const [i,g] of all.entries()){
            if(i && landRank.compare(all[i-1][0],g[0])>0) throw Error('Land order in '+id);
            for(const [j,o] of g.entries()){
              if(j && (!landRank.sameLand(g[0],o)||landRank.compare(g[j-1],o)>0))
                throw Error('Option order or anchor in '+id);
              const ticks=o.parts.reduce((n,p)=>n+Math.round(10*p.points),0);
              if(ticks/10!==o.total||o.total>o.ceiling||o.ceiling>100) throw Error('Score in '+id);
              if(o.r.land_status==='operating resort or private club land' && !o.blocked)
                throw Error('Missing resort block in '+id);
              if(o.r.review?.skiAreas?.length && !o.blocked && o.resort!=='clear')
                throw Error('Missing ski-area hold in '+id);
            }
          }
          (groups[region] ||= []).push(...shown.map(g=>g[0]));
          lists[id]=[region,label,shown.length];
          report.push([id,rows.length,all.length,before.length,shown.length]);
          largest[id]=Math.max(0,...shown.map(g=>g.length));
          for(const [index,group] of shown.entries()){
            const head=group[0];
            if(landRank.eligible(head)) leaders.push(head);
            for(const [i,o] of group.entries()){
              if(!liked.has(o.r.snowrecon_id)) continue;
              validation.push({id,rank:index+1,leader:head.r.snowrecon_id,option:i+1,options:group.length,
                plot:o.r.snowrecon_id,score:o.total,ceiling:o.ceiling,blocked:o.blocked,
                points:o.parts.map(p=>[p.label,p.value,p.points,p.max])});
            }
          }
        }
        const tabs={totals:Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,landRank.lands(v).length])),lists};
        if(!${process.argv.includes("--lands")}) return tabs;
        const top={},counts={};
        for(const country of ['USA','Japan']){
          const eligible=landRank.lands(leaders.filter(o=>o.r.cf===country));
          counts[country]=eligible.length;
          top[country]=eligible.slice(0,5)
            .map(([o])=>[o.r.snowrecon_id,o.total]);
        }
        return {report,top,validation,tabs,largest,counts,audit,live};
      }
      return snowCatalog().map(({id,rows})=>[id,rows.map(row=>{
        if(row.surveyArea||landRank.searchOnly(row)){
          const a=row.surveyArea, o=rankedOption(row);
          return [SnowReconMap.plotId(row),row.lat,row.lon,a?.geometry||null,
            {tier:o.searchOnly?'search area':o.blocked?'Not a lead':'whole lots',
             lots:o.facts.lots??null,area:a?.area??null,vertical:o.facts.vertical??null,
             back:o.facts.back??null,vote:row.u}];
        }
        const values=snowValues.get(row.snowrecon_id),o=rankedOption(row);
        return [SnowReconMap.plotId(row),row.lat,row.lon,
          row.plotGeometry||row.westGeometry||row.review?.geometry||values?.geometry||null,
          {...facts(row,values,snowTerrainRows[row.snowrecon_id]),tier:landRank.category(o),vertical:o.facts.vertical??null,back:o.facts.back??null}];
      })]);
    };
    function snowCatalog(){`,
  );
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    const page = await browser.newPage(),
      errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== "https://land.test") return route.abort();
      if (url.pathname === "/index.html")
        return route.fulfill({ body: html, contentType: "text/html" });
      if (url.pathname === "/data/snowrecon_us_r2_route_detail.json")
        return route.fulfill({
          path: path.resolve(
            docs,
            "..",
            "data/snowrecon_us_r2_route_detail.json",
          ),
        });
      const file = path.resolve(docs, "." + url.pathname);
      if (!file.startsWith(docs + path.sep) || !fs.existsSync(file)) {
        errors.push(url.pathname);
        return route.fulfill({ status: 404 });
      }
      return route.fulfill({ path: file });
    });
    await page.goto("https://land.test/index.html#snowrecon");
    await page.waitForSelector("#snowRegionTab");
    const rows = await page.evaluate(async () =>
      JSON.stringify(await window.researchInventory()),
    );
    assert.deepEqual(errors, []);
    if (process.argv.includes("--score-snapshot")) return process.stdout.write(rows+"\n");
    if (process.argv.includes("--lands")) {
      if (process.argv.includes("--tabs")) fs.writeFileSync(path.join(docs,"snowrecon_tabs.json"),JSON.stringify(JSON.parse(rows).tabs)+"\n");
      const {live,...summary}=JSON.parse(rows);
      if(process.argv.includes("--tabs")) fs.writeFileSync(path.join(docs,"snowrecon_live_map.json"),JSON.stringify(live)+"\n");
      process.stdout.write(JSON.stringify(summary)+"\n");
      return;
    }
    if (process.argv.includes("--tabs")) {
      fs.writeFileSync(path.join(docs,"snowrecon_tabs.json"),rows+"\n");
      return;
    }
    assert.ok(
      JSON.parse(rows).flatMap(([, d]) => d).length > 3400,
      "Incomplete catalog",
    );
    process.stdout.write(rows);
  } finally {
    await browser.close();
  }
}
inventory().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
