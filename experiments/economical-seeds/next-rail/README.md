# GridAtlas mainline rail discovery

**Observed capability.** Activate a national rail network only on request, render its line geometry at national and local scales, and select a rendered track at local scale. The controlled source proof and pinned desktop Chrome observation passed.

## What ran

GridAtlas shell 202608300453, composition 202611222343, MapLibre GL JS 3.6.2. The `mainline_rail` control starts hidden and has `preload: false`. On first activation, the shell requests `/uk_mainline_railways.geojson`, which the bridge resolves through a digest-checked manifest to the mainline Parquet partition. The manifest specifies **89,933 rows** and **16,109,232 bytes**. The bridge queries the full partition in feature-index order, reconstructs one GeoJSON collection, closes the query connection, and releases the serialized payload cache. Shell hydration publishes the collection through MapLibre `setData`.

MapLibre's GeoJSON worker builds a `geojson-vt` index and serves tiles to the map's covering-tiles loop. The layer keeps an orange 1.5-pixel style at the two tested scales. Tile selection and geometry simplification belong to the renderer. User selection queries rendered features on visible layers. Here the data plane selectively hydrates by **layer** and the renderer selectively draws by **viewport**.

The other railway control is a preloaded point layer for `data/railways.geojson` with 3,596 positions. It has a different source, geometry and activation rule. The point retrieval benchmark remains valid for that asset.

## Evidence

- Source/manifest proof checked exact Git blobs and manifest SHA-256. The real streaming bridge and shell toggle functions ran against a controlled single LineString row and simulated MapLibre source. One bridge query, one connection close, one payload release and one source update were observed across activate, hide and reactivate. [Source receipt](rail-source-receipt.json)
- Live Chrome 158 desktop triggered the original layer control. Startup showed zero partition queries. Activation produced one query and one payload release for 89,933 rows. The national viewport at zoom 5 and London at zoom 12 each yielded rendered LineStrings. A real pointer click resolved a visible Elizabeth Line track and showed Transport for London. Hide removed the line hits; reactivation restored them with the query counter still at one. [Browser receipt](rail-browser-verified.json)
- The first browser harness compared a payload-release counter before serialization finished. It successfully observed both scales and the popup, then failed that premature assertion. The passing harness waits for release and takes a settled counter before hide/show. Nothing in the application was changed. [First browser receipt](rail-browser-receipt.json)

Git blobs and STARS identities are retained in the source receipt. Shell **1731**, map engine **1732**, bridge **6504**, mainline partition SHA-256 **4cbd1a2b59a33e5e7d8416301cbe357941c94d70db5ca1410a04a9da2a1884cc**. The browser observed the declared partition digest via the bridge. The source proof verified the manifest bytes independently. It did not download and re-hash the 16 MB partition as another transfer.

Renderer hit counts describe viewport queries and can include tile fragments, so they give neither network coverage nor unique railway counts. The local selection used a rendered name and popup; the rendered object had no exposed numeric feature ID. Observed behaviour covers one pinned generation and one desktop browser. Visual quality, universal performance, basemap tile coverage and rail network completeness remain unmeasured. Document-level DevTools observations do not enumerate DuckDB worker transfers.

## Reproduce

Run Node.js 22 or newer from this directory. A local GridAtlas clone containing the commit can be supplied as the optional second argument to the source proof. Otherwise it reads the exact source through pinned raw GitHub URLs. It always reads the small public data manifest. The browser test requires desktop Chrome or Chromium and network access to GridAtlas and its published dependencies. It refuses a live generation or cartridge digest other than the pinned ones.

```text
node rail-source.mjs fresh-source.json
node rail-browser.mjs /path/to/chromium fresh-browser.json
```

Both scripts write new receipts. Use the source-only proof when testing the contract without another full layer download.

## Dependencies

- [Pinned GridAtlas shell and mainline layer](https://github.com/Ventusltd/gridatlas/blob/afffa9781f6130529ae93052604cd3d98d172a35/atlas/releases/202608300453-atlas-v9/index.html#L183-L199)
- [Pinned engine hydration and selection](https://github.com/Ventusltd/gridatlas/blob/afffa9781f6130529ae93052604cd3d98d172a35/atlas/releases/202608300453-atlas-v9/ventus-corev8engine.js#L1107-L1398)
- [Pinned DuckDB-Wasm bridge](https://github.com/Ventusltd/gridatlas/blob/afffa9781f6130529ae93052604cd3d98d172a35/atlas/cartridges/202609241251-streaming-parquet-bridge-v9-5.js#L212-L322)
- [Published data release manifest](https://ventusltd.github.io/data-gridatlas/202608291237-data-gridatlas/data/manifest.json)
- [MapLibre GeoJSON source options](https://github.com/maplibre/maplibre-gl-js/blob/v3.6.2/src/source/geojson_source.ts#L155-L178), [worker tile index](https://github.com/maplibre/maplibre-gl-js/blob/v3.6.2/src/source/geojson_worker_source.ts#L67-L76), and [covering-tiles selection](https://github.com/maplibre/maplibre-gl-js/blob/v3.6.2/src/source/source_cache.ts#L463-L485)

