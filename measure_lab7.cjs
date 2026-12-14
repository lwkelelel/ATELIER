const fs = require('node:fs');
const path = require('node:path');
const {chromium, devices} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {spawn, spawnSync} = require('node:child_process');
const {setTimeout: delay} = require('node:timers/promises');
const url = new URL((process.env.ATELIER_URL || 'http://127.0.0.1:5000/catalog').trim().replace(/^(https?)\\+:/i, '$1:')).href;

async function startLocalAtelier() {
 const address = new URL(url);
 if (address.protocol !== 'http:' || !['127.0.0.1','localhost'].includes(address.hostname)) return;
 const reachable = async () => {
   try {
     const response = await fetch(url, {signal:AbortSignal.timeout(2000)});
     await response.body?.cancel();
     return true;
   } catch (error) {
     if (error.cause?.code === 'ECONNREFUSED') return false;
     throw error;
   }
 };
 if (await reachable()) return;
 const python = path.join(__dirname,'.venv','Scripts','python.exe');
 let launchError;
 console.log('Запускаю Flask для замеров: ' + address.origin);
 const server = spawn(python, ['-m','flask','--app','app','run','--no-reload','--host',address.hostname,'--port',address.port || '80'], {
   cwd:__dirname, windowsHide:true, stdio:'inherit'
 });
 server.on('error', error => { launchError = error; });
 const stop = () => {
   if (server.pid && server.exitCode === null) {
     spawnSync('taskkill.exe',['/PID',String(server.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'});
   }
 };
 try {
   for (let attempt=0; attempt<40; attempt++) {
     if (launchError) throw launchError;
     if (server.exitCode !== null) throw new Error('Flask завершился с кодом ' + server.exitCode);
     if (await reachable()) return stop;
     await delay(250);
   }
   throw new Error('Flask не ответил по адресу ' + url);
 } catch (error) {
   stop();
   throw error;
 }
}
const out = process.argv[2] || 'lab7-results';
fs.mkdirSync(out, {recursive:true});
async function main() {
 const browser = await chromium.launch({channel:'msedge', headless:true,args:['--enable-precise-memory-info']});
 try {
 const page = await browser.newPage({viewport:{width:1365,height:768}});
 await page.addInitScript(() => {
   window.samples = {};
   for(const type of ['paint','largest-contentful-paint','layout-shift','longtask','event']) {
     if (!PerformanceObserver.supportedEntryTypes.includes(type)) continue;
     samples[type] = [];
     new PerformanceObserver(list => {
       samples[type].push(...list.getEntries().map(entry => ({
         ...entry.toJSON(), interactionId:entry.interactionId
       })));
     }).observe({type, buffered:true, ...(type==='event'?{durationThreshold:16}:{})});
   }
   window.inputs = {};
   const capture = event => {
     if (!event.target.closest('#categoryFilter, #searchInput, .catalog-products')) return;
     const start = performance.now();
     requestAnimationFrame(() => (inputs[event.type] ??= []).push(performance.now()-start));
   };
   for(const event of ['pointerdown','pointerover','click','input']) addEventListener(event,capture,true);
 });
 await page.coverage.startCSSCoverage({resetOnNavigation:false});
 await page.goto(url);
 await page.locator('#catalogProducts > *').first().waitFor();
 await page.screenshot({path:path.join(out,'catalog.png')});
 const memory = [];
 for(let i=0;i<4;i++) {
   if(i) await page.waitForTimeout(5000);
   memory.push(await page.evaluate(() => performance.memory?.usedJSHeapSize ?? null));
 }
 const initial = await page.evaluate(() => Object.fromEntries(Object.entries(samples).map(([k,v])=>[k,v.slice()])));
 const cdp = await page.context().newCDPSession(page);
 await cdp.send('Performance.enable');
 const before = await cdp.send('Performance.getMetrics');
 const bundle = await page.evaluate(() => performance.getEntriesByType('resource').filter(entry=>/\.(css|js)(\?|$)/.test(entry.name)).map(({name,decodedBodySize,encodedBodySize})=>({name,decodedBodySize,encodedBodySize})));
 await page.locator('#searchInput').click();
 await page.locator('#searchInput').pressSequentially('Платье',{delay:160});
 await page.locator('#searchInput').fill('');
 await page.locator('#catalogProducts > *').first().hover();
 await page.locator('#categoryFilter').selectOption('dress');
 await page.locator('#categoryFilter').selectOption('all');
 const frames = await page.evaluate(() => new Promise(resolve => {
   const max = document.documentElement.scrollHeight-innerHeight;
   const intervals=[]; let start, previous;
   function step(now) {
     start ??= now;
     if(previous !== undefined) intervals.push(now-previous);
     previous=now;
     scrollTo(0,max*(1-Math.cos((now-start)*Math.PI/1000))/2);
     if(now-start<2000) requestAnimationFrame(step);
     else resolve(intervals);
   }
   requestAnimationFrame(step);
 }));
 const after = await cdp.send('Performance.getMetrics');
 await cdp.send('Overlay.setShowPaintRects',{result:true});
 await page.evaluate(()=>scrollTo(0,document.documentElement.scrollHeight/2));
 const flash=await cdp.send('Page.captureScreenshot',{format:'png',fromSurface:true});
 fs.writeFileSync(path.join(out,'rendering.png'),Buffer.from(flash.data,'base64'));
 await cdp.send('Overlay.setShowPaintRects',{result:false});
 const coverage = await page.coverage.stopCSSCoverage();
 const structure = await page.evaluate(() => {
   const nodes=[...document.querySelectorAll('*')];
   const depth=node=>node.parentElement?1+depth(node.parentElement):1;
   const durations=nodes.flatMap(node=>{
     const css=getComputedStyle(node);
     return [css.transitionProperty==='none'?'0s':css.transitionDuration,
             css.animationName==='none'?'0s':css.animationDuration]
       .flatMap(v=>v.split(',').map(s=>s.trim().endsWith('ms')?parseFloat(s):1000*parseFloat(s)))
       .filter(Boolean);
   });
   const selectors=[];
   function visit(rules) {
     for(const r of rules) {
       if(r.selectorText) selectors.push(r.selectorText);
       if(r.cssRules) visit(r.cssRules);
     }
   }
   for(const sheet of document.styleSheets) visit(sheet.cssRules);
   return {dom:nodes.length,depth:Math.max(...nodes.map(depth)),durations,selectors,
           viewport:document.querySelector('meta[name=viewport]')?.content};
 });
 // CDP trace records Paint and Layout events during a separate scroll.
 const traceEvents=[];
 cdp.on('Tracing.dataCollected',event=>traceEvents.push(...event.value));
 await cdp.send('Tracing.start',{categories:'devtools.timeline'});
 await page.evaluate(()=>scrollTo(0,0));
 await page.mouse.wheel(0,650);
 await page.waitForTimeout(650);
 const traceDone=new Promise(resolve=>cdp.once('Tracing.tracingComplete',resolve));
 await cdp.send('Tracing.end');
 await traceDone;
 fs.writeFileSync(path.join(out,'trace.json'),JSON.stringify({traceEvents}));
 // Positive control for the long-task observer, excluded from normal metrics.
 await page.evaluate(()=>{
   const button=document.createElement('button');
   button.id='lab7Task';
   button.textContent='Длинная задача (300 мс)';
   Object.assign(button.style,{position:'fixed',top:'5px',left:'5px',zIndex:'9999'});
   button.onclick=()=>{const end=performance.now()+300;while(performance.now()<end) {}};
   document.body.append(button);
 });
 await page.locator('#lab7Task').click();
 await page.waitForTimeout(250);
 const all=await page.evaluate(()=>({samples,inputs}));
 const mobile=await browser.newPage({...devices['Pixel 7'],defaultBrowserType:undefined});
 await mobile.goto(url);
 await mobile.locator('#catalogProducts > *').first().waitFor();
 const touch=await mobile.evaluate(()=>{
   window.swipes=[];
   let y;
   addEventListener('touchstart',event=>{y=event.touches[0].clientY;},{passive:true});
   addEventListener('touchend',event=>{swipes.push(y-event.changedTouches[0].clientY);},{passive:true});
   const element=document.elementFromPoint(190,410);
   const actions=[];
   for(let node=element;node;node=node.parentElement) actions.push(getComputedStyle(node).touchAction);
   return {actions,scale:visualViewport.scale};
 });
 const mc=await mobile.context().newCDPSession(mobile);
 const send=(type,y)=>mc.send('Input.dispatchTouchEvent',{type,touchPoints:y===undefined?[]:[{x:190,y}]});
 touch.scrollPositions=[];
 for(let i=0;i<10;i++) {
   await mobile.evaluate(()=>scrollTo(0,0));
   await send('touchStart',410);
   for(const y of [365,320,275,230,185]) await send('touchMove',y);
   await send('touchEnd');
   await mobile.waitForTimeout(450);
   touch.scrollPositions.push(await mobile.evaluate(()=>scrollY));
 }
 touch.swipes=await mobile.evaluate(()=>swipes);
 await mobile.evaluate(()=>scrollTo(0,0));
 for(let i=0;i<2;i++){await send('touchStart',410);await send('touchEnd');}
 await mobile.waitForTimeout(500);
 touch.after=await mobile.evaluate(()=>visualViewport.scale);
 await mobile.screenshot({path:path.join(out,'mobile.png')});
 fs.writeFileSync(path.join(out,'raw.json'),JSON.stringify({browser:browser.version(),url,initial,all,memory,frames,bundle,structure,touch,before,after,trace:{paint:traceEvents.filter(e=>e.name==='Paint').length,layout:traceEvents.filter(e=>e.name==='Layout').length},coverage:coverage.map(e=>({url:e.url,length:e.text.length,ranges:e.ranges}))},null,2));
 } finally {await browser.close();}
}
async function run() {
 const stop = await startLocalAtelier();
 try { await main(); }
 finally { stop?.(); }
}
run().catch(error=>{console.error(error);process.exitCode=1;});


