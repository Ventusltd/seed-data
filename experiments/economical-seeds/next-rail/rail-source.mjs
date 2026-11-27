import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {writeFile} from 'node:fs/promises';
import vm from 'node:vm';

const GRIDATLAS = 'afffa9781f6130529ae93052604cd3d98d172a35';
const R = 'atlas/releases/202608300453-atlas-v9/';
const BRIDGE = 'atlas/cartridges/202609241251-streaming-parquet-bridge-v9-5.js';
const DATA = 'https://ventusltd.github.io/data-gridatlas/202608291237-data-gridatlas/data/';
const [outfile = 'rail-source-receipt.json', repo] = process.argv.slice(2);
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const gitBlob = bytes => createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
async function request(url) {
  const result = await fetch(url, {signal:AbortSignal.timeout(20000)});
  assert(result.ok, 'HTTP '+result.status+' at '+url);
  return Buffer.from(await result.arrayBuffer());
}
async function grid(path, pin) {
  const raw = repo ? execFileSync('git',['--no-lazy-fetch','-C',repo,'show',GRIDATLAS+':'+path])
    : await request('https://raw.githubusercontent.com/Ventusltd/gridatlas/'+GRIDATLAS+'/'+path);
  assert.equal(gitBlob(raw),pin, path);
  return raw.toString('utf8');
}

const [engine,shell,bridge,manifestBytes] = await Promise.all([
  grid(R+'ventus-corev8engine.js','c53342c2cab7086cbd26be90f5524647165f76aa'),
  grid(R+'index.html','0b27ff625f14a5dcccaca4901f481d06cf58e56c'),
  grid(BRIDGE,'62a6ade186de4ed6848d017b3b3b410b028efa87'),
  request(DATA+'manifest.json'),
]);
assert.equal(sha256(manifestBytes),'3246dbdaa042ae8352ec9b7128cb6c2fe65e4f1aba0534302510661828df2526');
const manifest = JSON.parse(manifestBytes);
const partition = manifest.artifacts.find(row => row.path==='partitions/uk_mainline_railways.parquet');
assert.equal(partition.rows,89933);
assert.equal(partition.bytes,16109232);
assert.equal(partition.sha256,'4cbd1a2b59a33e5e7d8416301cbe357941c94d70db5ca1410a04a9da2a1884cc');
assert.equal(manifest.artifacts.find(row=>row.path==='partitions/railways.parquet').rows,3596);

function layer(id) {
  const source = shell.match(new RegExp(String.raw`\{ id: "\$\{id\}"[^\n]+\}`.replace('\\$\\{id\\}',id)));
  assert(source,id);
  return vm.runInNewContext('('+source[0]+')',{});
}
const line = layer('mainline_rail'), points = layer('rail');
assert.equal(line.url,'/uk_mainline_railways.geojson');
assert.equal(line.type,'line');
assert.equal(line.preload,false);
assert.equal(line.color,'#ff8800');
assert.equal(line.width,1.5);
assert.equal(points.type,'point');
assert.equal(points.preload,true);
assert.equal(points.url,'data/railways.geojson');
assert(shell.includes('maplibre-gl@3.6.2/dist/maplibre-gl.js'));

const fetches = [], queries = [], closed = [];
const sample = {
  type:'LineString',
  coordinates:[[-0.12,51.51],[-0.11,51.52]],
};
const fixture = {source_id:'mainline',feature_index:12, feature_id:'sample', geometry_json:JSON.stringify(sample),properties_json:'{"name":"fixture rail"}'};
const context = vm.createContext({
  window:{location:{href:'https://ventusltd.github.io/gridatlas/atlas/'}},
  URL,TextDecoder,TextEncoder,Response,ReadableStream,DOMException,crypto:globalThis.crypto,
  performance,queueMicrotask:()=>{},console,
});
context.window.fetch = async (url, options) => {
  fetches.push({url,cache:options?.cache});
  assert.equal(url,DATA+'manifest.json');
  return new Response(manifestBytes);
};
context.window.__GRIDATLAS_DUCKDB_RUNTIME__ = {
  module_url:'https://cdn.jsdelivr.net/npm/@duckdb/duckdb-wasm@1.29.0/+esm',
  promise:Promise.resolve({database:{connect:async()=>({
    query: async sql => { queries.push(sql); return {toArray:()=>[fixture]}; },
    close: async () => closed.push(true),
  })}}),
};
vm.runInContext(bridge,context,{filename:BRIDGE});
const state = context.window.__GRIDATLAS_MAP_READY__;
assert.equal(state.parquet_requests,0);
assert.equal(state.duckdb_runtime_started,false);
assert.equal(fetches.length,0);

const response = await context.window.fetch(line.url);
const hydrated = await response.json();
assert.equal(queries.length,1);
assert.equal(response.headers.get('X-GridAtlas-Data-Plane'),'V9-PARQUET-DUCKDB-STREAMED-RESPONSE');
assert(queries[0].includes(DATA+partition.path));
assert(queries[0].includes('ORDER BY feature_index'));
assert.equal(hydrated.features[0].id,'sample');
assert.deepEqual(hydrated.features[0].geometry,sample);
assert.equal(hydrated.features[0].properties.name,'fixture rail');
assert.equal(closed.length,1);
assert.equal(state.released_payloads,1);
assert.equal(state.loaded_on_demand[line.url].parquet,partition.path);

const shellFrom = engine.indexOf('function handleLayerToggle');
const shellTo = engine.indexOf('map.on(\'load\',',shellFrom);
assert(shellFrom >= 0 && shellTo > shellFrom);
const requests=[], layout=[], geometry=[];
const shellContext = {
  map:{
    getLayer:id => id==='l-mainline_rail',
    setLayoutProperty: (_,key,value) => layout.push({key,value}),
    getSource:id => { assert.equal(id,'src-mainline_rail'); return {setData:value => geometry.push(value)}; },
  },
  statusMode:false,
  _visibleInteractiveIds:[],
  _visibleHoverIds:[],
  layerConfigById:new Map([[line.id,line]]),
  RUNTIME_STATE:{[line.id]:{loaded:false,loading:false}},
  REPD_IDS:[], TRANSIT_IDS:[],
  networkQueue:{add:fn=>fn()},
  fetchAndParseGeoJSON:async url => {requests.push(url); return hydrated.features;},
  updateUIState:()=>{},
};
vm.createContext(shellContext);
vm.runInContext(engine.slice(shellFrom,shellTo),shellContext,{filename:R+'ventus-corev8engine.js'});
shellContext.handleLayerToggle(line.id,true);
await new Promise(setImmediate);
shellContext.handleLayerToggle(line.id,false);
shellContext.handleLayerToggle(line.id,true);
await new Promise(setImmediate);
assert.equal(requests.length,1);
assert.equal(requests[0],line.url);
assert.equal(geometry.length,1);
assert.equal(geometry[0].features[0].geometry.type,'LineString');
assert.deepEqual(layout.map(x=>x.value),['visible','none','visible']);
assert(engine.includes('queryRenderedFeatures(e.point, { layers: _visibleInteractiveIds })'));

const summary = {
  status:'passed',
  scope:'Exact source and declared dataset identity; one controlled DuckDB row and mock MapLibre source for mechanism checks.',
  source:{
    gridatlasCommit:GRIDATLAS,
    engine:{path:R+'ventus-corev8engine.js',blob:'c53342c2cab7086cbd26be90f5524647165f76aa',tablet:1732,elementIds:{fetchAndParseGeoJSON:5647,hydrateLayer:5804,selectRenderedFeature:5811,handleLayerToggle:8736}},
    shell:{path:R+'index.html',blob:'0b27ff625f14a5dcccaca4901f481d06cf58e56c',tablet:1731},
    bridge:{path:BRIDGE,blob:'62a6ade186de4ed6848d017b3b3b410b028efa87',tablet:6504,elementIds:{queryOnDemand:8351,resolvePartition:143597}},
    maplibreVersion:'3.6.2',
  },
  data:{root:DATA,manifestSha256:sha256(manifestBytes),partition},
  layers:{line,points},fixture:{queries:queries.length,connectionClose:closed.length,releasedPayloads:state.released_payloads,
  initialParquetRequests:0,sourceUpdates:geometry.length,renderVisibility:layout.map(x=>x.value)},
};
await writeFile(outfile,JSON.stringify(summary,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:summary.status, partition:partition.path, documentedRows:partition.rows}));

