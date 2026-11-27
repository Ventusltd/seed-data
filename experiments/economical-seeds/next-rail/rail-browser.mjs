import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp, readFile, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {setTimeout as sleep} from 'node:timers/promises';

const [chrome, outfile = 'rail-browser.json', url = 'https://ventusltd.github.io/gridatlas/atlas/'] = process.argv.slice(2);
if (!chrome) throw Error('usage: node rail-browser.mjs CHROME [RECEIPT] [ATLAS_URL]');
const expected = {
  generation: '202611222343',
  bridge: '60be8215ba873ac2886786bf6e3fd51e5764e7c5e26684fde71ebe9974a329a2',
  partition: 'partitions/uk_mainline_railways.parquet',
  sha256: '4cbd1a2b59a33e5e7d8416301cbe357941c94d70db5ca1410a04a9da2a1884cc',
  rows: 89933,
};
const profile = await mkdtemp(join(tmpdir(), 'seed-rail-chrome-'));
const browser = spawn(chrome, ['--headless=new','--no-first-run','--no-default-browser-check',
  '--disable-background-networking','--remote-debugging-port=0','--window-size=1400,900',
  '--use-angle=swiftshader','--enable-unsafe-swiftshader', '--user-data-dir=' + profile, 'about:blank'],
{windowsHide:true, stdio:'ignore'});

let socket, sequence = 0, session;
const awaiting = new Map();
const requests = new Set();
const checks = {};
const started=Date.now();
let stage = 'chrome';
function until(fn, timeout, description) {
  const start = Date.now();
  return (async () => {
    while (Date.now() - start < timeout) {
      const result = await fn();
      if (result) return result;
      await sleep(200);
    }
    throw new Error('Timeout: ' + description);
  })();
}
function call(method, params = {}, scoped = true) {
  const id = ++sequence;
  return new Promise((resolve,reject) => {
    const timeout = setTimeout(() => {
      awaiting.delete(id);
      reject(new Error('CDP timeout: ' + method));
    }, 12_000);
    awaiting.set(id, {resolve,reject,timeout});
    socket.send(JSON.stringify({id, method, params, ...(scoped && session ? {sessionId:session} : {})}));
  });
}
async function run(expression) {
  const response = await call('Runtime.evaluate', {expression,returnByValue:true,awaitPromise:true});
  if (response.exceptionDetails) throw new Error(response.exceptionDetails.exception?.description || expression);
  return response.result.value;
}
const query = (expression, timeout = 30_000) => until(() => run(expression), timeout, expression);
const state = String.raw`(() => {
  const map = window.__GRIDATLAS_V9_MAP__;
  const bridge = window.__GRIDATLAS_MAP_READY__;
  const atlas = window.__GRIDATLAS_ATLAS__;
  if (!map || !map.getLayer('l-mainline_rail') || !bridge || !atlas) return null;
  const selected = Object.entries(bridge.loaded_on_demand).find(([key]) => key.endsWith('/uk_mainline_railways.geojson'));
  return { generation: atlas.generation, bridgeDigest: atlas.loaded_cartridges.find(row => row.id === 'streaming-parquet-bridge')?.sha256,
    layer:map.getLayer('l-mainline_rail').type, source:map.getLayer('l-mainline_rail').source,
    visibility:map.getLayoutProperty('l-mainline_rail','visibility'),
    paint:{color:map.getPaintProperty('l-mainline_rail','line-color'),width:map.getPaintProperty('l-mainline_rail','line-width')},
    checkbox: Boolean(document.querySelector('input[data-layer-id=mainline_rail]')),
    rail: selected?.[1] || null, parquetRequests:bridge.parquet_requests, releasedPayloads:bridge.released_payloads,
    railFailure:bridge.stream_failures.find(x => x.pathname?.endsWith('/uk_mainline_railways.geojson'))?.message };
})()`;
const rendered = String.raw`(() => {
  const m=window.__GRIDATLAS_V9_MAP__, layer='l-mainline_rail';
  if (!m.isSourceLoaded('src-mainline_rail')) return null;
  const features=m.queryRenderedFeatures({layers:[layer]});
  if (!features.length) return null;
  const bounds=m.getCanvas().getBoundingClientRect();
  let click;
  outer: for(const f of features.slice(0,240)) {
    const sequences=f.geometry.type==='LineString'?[f.geometry.coordinates]:f.geometry.coordinates;
    for(const seq of sequences) {
      for(let i=1;i<Math.min(seq.length,12);i++) {
        const a=m.project(seq[i-1]),b=m.project(seq[i]);
        const p=[(a.x+b.x)/2,(a.y+b.y)/2];
        if (p[0] < bounds.width*0.27 || p[0]>bounds.width*0.85 || p[1]<150 || p[1]>bounds.height-100) continue;
        const x=p[0]+bounds.x,y=p[1]+bounds.y;
        if(document.elementFromPoint(x,y)!==m.getCanvas()) continue;
        const picked=m.queryRenderedFeatures(p,{layers:[layer]})[0];
        if (picked) { click={x,y,id:picked.id ?? null, name:picked.properties?.name ?? null}; break outer; }
      }
    }
  }
  return {zoom:m.getZoom(),hits:features.length,geometry:[...new Set(features.map(f=>f.geometry.type))],
    identities:[...new Set(features.map(f=>f.id).filter(v=>v!=null))].slice(0,8), click};
})()`;

try {
  const port = await until(async () => {
    try {return (await readFile(join(profile,'DevToolsActivePort'),'utf8')).trim().split(/\r?\n/);} catch {return null;}
  }, 10_000, 'Chrome DevTools port');
  socket = new WebSocket('ws://127.0.0.1:' + port[0] + port[1]);
  socket.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.id && awaiting.has(message.id)) {
      const work = awaiting.get(message.id); awaiting.delete(message.id); clearTimeout(work.timeout);
      message.error ? work.reject(new Error(message.error.message)) : work.resolve(message.result);
    }
    if (message.method === 'Network.requestWillBeSent' && /uk_mainline_railways\.(geojson|parquet)/.test(message.params.request.url)) {
      requests.add(message.params.request.url);
    }
  });
  await new Promise((resolve,reject) => {
    socket.addEventListener('open',resolve,{once:true});
    socket.addEventListener('error',reject,{once:true});
  });
  checks.browser = (await call('Browser.getVersion',{},false)).product;
  const {targetId} = await call('Target.createTarget',{url:'about:blank'},false);
  session = (await call('Target.attachToTarget',{targetId,flatten:true},false)).sessionId;
  await call('Page.enable'); await call('Runtime.enable'); await call('Network.enable');
  await call('Emulation.setDeviceMetricsOverride',{width:1400,height:900,deviceScaleFactor:1,mobile:false});
  stage='bootstrap';
  const nav = await call('Page.navigate',{url});
  assert(!nav.errorText, nav.errorText);
  checks.before=await query(state,55_000);
  assert.equal(checks.before.generation, expected.generation);
  assert.equal(checks.before.bridgeDigest,expected.bridge);
  assert.equal(checks.before.layer,'line');
  assert.equal(checks.before.source,'src-mainline_rail');
  assert.equal(checks.before.visibility,'none');
  assert.equal(checks.before.rail,null);
  assert(checks.before.checkbox);
  stage='activate UK mainline layer';
  await run("document.querySelector('input[data-layer-id=mainline_rail]').click(); true");
  checks.hydrated=await query('(() => { const s='+state+'; return (s?.rail && s.releasedPayloads > '+checks.before.releasedPayloads+' || s?.railFailure) ? s : null; })()', 95_000);
  assert(!checks.hydrated.railFailure, checks.hydrated.railFailure);
  assert.deepEqual(checks.hydrated.rail,{parquet:expected.partition,rows:expected.rows,sha256:expected.sha256});
  assert.equal(checks.hydrated.visibility,'visible');
  stage='national viewport';
  await run("window.__GRIDATLAS_V9_MAP__.jumpTo({center:[-3.5,54],zoom:5});true");
  checks.national=await query(rendered);
  assert.equal(checks.national.zoom,5);
  assert(checks.national.geometry.every(type => /LineString$/.test(type)));
  stage='detailed viewport';
  await run("window.__GRIDATLAS_V9_MAP__.jumpTo({center:[-0.125,51.515],zoom:12});true");
  checks.detail=await query('(() => { const r='+rendered+'; return r?.click ? r : null; })()');
  assert.equal(checks.detail.zoom,12);
  assert(checks.detail.geometry.every(type => /LineString$/.test(type)));
  stage='feature click';
  const {x,y}=checks.detail.click;
  await call('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',clickCount:1});
  await call('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',clickCount:1});
  checks.popup=await query("document.querySelector('.maplibregl-popup-content')?.innerText?.trim()",8_000);
  assert(checks.detail.click.name);
  assert(checks.popup.includes(checks.detail.click.name));
  stage='visibility toggle and reuse';
  const settledBeforeToggle=await query(state);
  const toggle="document.querySelector('input[data-layer-id=mainline_rail]').click();true";
  await run(toggle);
  checks.hidden=await query("window.__GRIDATLAS_V9_MAP__.queryRenderedFeatures({layers:['l-mainline_rail']}).length === 0");
  await run(toggle);
  checks.restored=await query(rendered);
  checks.after=await query(state);
  assert.equal(checks.after.parquetRequests,settledBeforeToggle.parquetRequests);
  assert.equal(checks.after.releasedPayloads,settledBeforeToggle.releasedPayloads);
  stage='pass';
} catch (error) {
  checks.error = String(error.message).replaceAll(profile,'<browser-profile>');
  try {
    checks.diagnostic=await run("({title:document.title,generation:window.__GRIDATLAS_ATLAS__?.generation ?? null, map:!!window.__GRIDATLAS_V9_MAP__, bridge:!!window.__GRIDATLAS_MAP_READY__, railwayFailures:window.__GRIDATLAS_MAP_READY__?.stream_failures?.filter(x=>x.pathname?.includes('mainline')) ?? []})");
  } catch {}
  process.exitCode=1;
} finally {
  if (socket?.readyState === WebSocket.OPEN) {
    try { await Promise.race([call('Browser.close',{},false),sleep(1500)]); } catch {}
  }
  socket?.close();
  browser.kill();
  for (const entry of awaiting.values()) clearTimeout(entry.timeout);
  await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:100}).catch(()=>{});
  const receipt={status:stage==='pass'?'passed':'bounded failure',stage,scope:'Pinned live composition and desktop viewport; no complete coverage or timing guarantee.',url,expected,checks,elapsedMs:Date.now()-started,documentNetworkRequests:[...requests]};
  await writeFile(outfile,JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({status:receipt.status,stage,error:checks.error}));
}

