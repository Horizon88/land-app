const { chromium } = require('playwright')
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict')
;(async()=>{
const browser=await chromium.launch({channel:'chrome'})
try {
for(const width of [390,1280]){
 const p=await browser.newPage({viewport:{width,height:844}})
 const errors=[];p.setDefaultTimeout(15000)
 p.on('pageerror',e=>console.log(e.message) || errors.push(e.message))
 await p.route('**/*',route=>{
 const u=new URL(route.request().url()),file=path.resolve('.'+u.pathname)
 if(u.hostname!=='land.test'||!file.startsWith(path.resolve('docs')+path.sep)||!fs.existsSync(file))return route.abort()
 return route.fulfill({path:file})
 })
 await p.goto('https://land.test/docs/snowrecon_us/report-ready/baker-186/index.html')
 await p.waitForSelector('main article a.plot-open')
 await p.evaluate(()=>document.querySelectorAll('details').forEach(v=>v.open=true))
 assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth),width)
 const links=p.locator('main article a.plot-open')
 assert.equal(await links.count(),3)
 const hrefs=await links.evaluateAll(ns=>ns.map(n=>n.href))
 assert.equal(new Set(hrefs).size,3)
 const id=new URL(hrefs[0]).searchParams.get('plot')
 await links.first().click()
 await p.waitForFunction(id=>document.querySelector('.snow-progress')?.textContent.includes(id),id)
 assert.equal(await p.locator('#snowRegionTab').inputValue(),'dossier-us-eor123')
 assert.deepEqual(errors,[])
 console.log(width,id,'ok')
 await p.close()
}
}finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
