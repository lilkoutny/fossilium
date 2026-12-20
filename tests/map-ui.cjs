const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require('playwright');
const root=path.resolve(__dirname,'..'),out=path.join(root,'.content-state',process.env.FOSSILIUM_MAP_QA_URL?'map-qa-live':'map-qa');
fs.mkdirSync(out,{recursive:true});
const catalog=JSON.parse(fs.readFileSync(path.join(root,'locales','dinodex.json'),'utf8'))
    .sort((a,b)=>a.name.localeCompare(b.name,'de',{sensitivity:'base'}));
const server=http.createServer((req,res)=>{
  const u=new URL(req.url,'http://localhost'),file=path.resolve(root,'.'+(u.pathname==='/'?'/index.html':u.pathname));
  if(!file.startsWith(root+path.sep))return res.writeHead(403).end();
  fs.readFile(file,(err,body)=>{
    if(err)return res.writeHead(404).end();
    res.setHeader('Content-Type',({'.svg':'image/svg+xml','.json':'application/json; charset=utf-8','.png':'image/png','.js':'text/javascript','.css':'text/css'})[path.extname(file)] || 'text/html; charset=utf-8');res.end(body);
  });
});
(async()=>{
  await new Promise(r=>server.listen(0,'127.0.0.1',r));
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  const results=[];
  try{
    for(const [width,height,name] of [[1440,1000,'desktop'],[390,844,'mobile']]){
      const page=await browser.newPage({viewport:{width,height}});
      const errors=[];page.on('pageerror',err=>errors.push(err.message));
      const base=process.env.FOSSILIUM_MAP_QA_URL || 'http://127.0.0.1:'+server.address().port+'/';
      await page.goto(base+'#weltkarte',{waitUntil:'networkidle'});
      await page.locator('#fundortKarte').waitFor();
      assert.equal(await page.locator('#markerEbene .marker').count(),catalog.length);
      assert.equal(await page.locator('.fundort-knopf').count(),catalog.length);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      const bbox=await page.locator('.map-land').evaluate(el=>{const b=el.getBBox();return {w:b.width,h:b.height}});
      assert.ok(bbox.w>900 && bbox.h>400,'real coastline must render');
      // Original coordinates remain geographically exact.
      const trex=await page.locator('#markerEbene .marker[data-dino="tyrannosaurus"] .punkt').evaluate(c=>({x:+c.getAttribute('cx'),y:+c.getAttribute('cy')}));
      assert.ok(Math.abs(trex.x-(73/360*1000))<.01);assert.ok(Math.abs(trex.y-(43/180*500))<.01);
      // Period filters keep the map/list subset and leave the independent Dinodex grid untouched.
      const periods=['Trias','Jura','Kreide'];
      const periodIds=period=>(period?catalog.filter(d=>d.zeit===period):catalog).map(d=>d.id);
      const visibleIds=selector=>page.locator(selector).evaluateAll(els=>els.map(e=>e.getAttribute('data-dino')).filter(Boolean));
      const allCards=await page.locator('#raster .karte-dino').count();
      const periodState=async period=>{
        const ids=periodIds(period),expected=ids.length;
        assert.equal(Number.parseInt(await page.locator('#fundortZaehler').innerText(),10),expected);
        assert.deepEqual(await page.locator('#kartenFilter button.chip[aria-pressed="true"]').evaluateAll(els=>els.map(e=>e.dataset.wert)),period?[period]:[]);
        assert.deepEqual(await visibleIds('#markerEbene .marker'),ids);
        assert.deepEqual(await visibleIds('#fundortListe .fundort-knopf'),ids);
        assert.equal(await page.locator('#raster .karte-dino').count(),allCards);
        if(!expected)assert.match(await page.locator('#fundortHinweis').innerText(),/noch keine/i);
      };
      await periodState(null);
      for(const period of periods){
        await page.locator(`#kartenFilter button.chip[data-wert="${period}"]`).click();
        await periodState(period);
      }
      const active=page.locator('#kartenFilter button.chip[data-wert="Kreide"]');
      await active.click();
      await periodState(null);
      await page.locator('#kartenFilter button.chip[data-wert="Jura"]').focus();
      await page.keyboard.press('Enter');
      await periodState('Jura');
      await page.keyboard.press('Space');
      await periodState(null);
      // Every tightly grouped place is separately reachable through the list.
      for(let i=0;i<catalog.length;i++){
        const button=page.locator('.fundort-knopf').nth(i),dino=await button.getAttribute('data-dino');
        await button.click();
        assert.equal(await page.locator('#artikel').evaluate(el=>el.classList.contains('aktiv')),true);
        assert.equal(dino,catalog[i].id);
        assert.equal(await page.locator('#artikel h1').textContent(),catalog[i].name);
        await page.getByRole('button',{name:'‹ Zurück zur Übersicht'}).click();
      }
      await page.locator('#markerEbene .marker').first().focus();
      await page.keyboard.press('Enter');
      assert.equal(await page.locator('#artikel h1').textContent(),catalog[0].name);
      await page.getByRole('button',{name:'‹ Zurück zur Übersicht'}).click();
      await page.locator('#markerEbene .marker').last().focus();await page.keyboard.press('Space');
      assert.equal(await page.locator('#artikel h1').textContent(),catalog.at(-1).name);
      await page.getByRole('button',{name:'‹ Zurück zur Übersicht'}).click();
      await page.locator('.karten-rahmen').scrollIntoViewIfNeeded();
      await page.locator('.karten-rahmen').screenshot({path:path.join(out,name+'.png')});
      await page.waitForFunction(()=>document.querySelectorAll('#newsRaster article').length===4);
      await page.getByRole('button',{name:'Alle Meldungen anzeigen'}).click();
      const expectedArchive=await page.evaluate(async()=>{
        const feeds=await Promise.all(['news-archiv.json','news.json'].map(url=>fetch(url).then(r=>r.json())));
        return sammleNews(...feeds).length;
      });
      assert.equal(await page.locator('#newsArchivListe li').count(),expectedArchive);
      assert.deepEqual(errors,[]);
      results.push({viewport:name,markers:catalog.length,placeButtons:catalog.length,newsCards:4,archive:expectedArchive,coastlineRendered:true,keyboard:true,periodFilters:{counts:Object.fromEntries(periods.map(period=>[period,periodIds(period).length])),toggleAndKeyboard:true,resetAll:true}});
      await page.close();
    }
    fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({passed:true,results},null,2));
    console.log(JSON.stringify({passed:true,results}));
  }finally{await browser.close();server.close();}
})().catch(err=>{console.error(err);server.close();process.exitCode=1;});
