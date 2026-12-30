// The generator's viewer: loads a scene from the API and draws each block type as one instanced mesh.
import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";

const link = new URLSearchParams(location.search);   // a link's settings (python -m generator shot uses them)
if (link.get("ui") === "0") document.body.classList.add("bare");
const canvas = document.getElementById("view");
const status = document.getElementById("status");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
renderer.localClippingEnabled = true;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x15181c);
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 20000);
camera.position.set(40, 30, 60);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xdfe8ff, 0x303030, 1.1));
const sun = new THREE.DirectionalLight(0xffffff, 1.6);
sun.position.set(-1, 2, 1.5);
scene.add(sun);
const fill = new THREE.DirectionalLight(0xffffff, 0.45);
fill.position.set(1, -0.5, -1);
scene.add(fill);

let design = new THREE.Group();
scene.add(design);
let gridHelper = null;
const meshCache = new Map();          // key -> BufferGeometry
const meshMaterials = {};             // material id -> {name, technique, textures} (complete models)

// Screens as the game draws them: each screen area is its model's faces with that material, drawn once a screen
// with the texture the server made for it (/api/screen: text in the game's fonts, images, Online and Offline). The
// models' own screen materials are hidden meanwhile (gameMaterial), as the game hides a text panel's other quarter
// turns. Unlit, as a lit display is.
function screenTexture(id) {
  if (screenTex.has(id)) return screenTex.get(id);
  const t = new THREE.Texture();
  t.flipY = false;
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  fetch("/api/screen?id=" + id).then(r => r.ok ? r.blob() : null)
    .then(b => b && createImageBitmap(b, { colorSpaceConversion: "none" }))
    .then(img => { if (img) { t.image = img; t.needsUpdate = true; wakeRender(); } })
    .catch(() => {});
  screenTex.set(id, t);
  return t;
}
function drawScreens() {
  if (screenGroup) { design.remove(screenGroup); screenGroup.traverse(o => { if (o.isMesh) o.material.forEach(m => m.dispose()); }); screenGroup = null; }
  const note = document.getElementById("screens-note");
  if (!sceneScreens || screensMode === "off") { if (note) note.textContent = ""; return; }
  screenGroup = new THREE.Group();
  const geos = new Map(), mats = new Map(), m4 = new THREE.Matrix4();
  let drawn = 0, off = 0;
  for (const sc of sceneScreens.screens) {
    const gk = sc.model + "|" + sc.material;
    if (!geos.has(gk)) {
      const src = meshCache.get(sc.model + "|" + detail);
      let g = null;
      if (src && src.userData.matIds) {
        const idx = src.userData.matIds.findIndex(id => (meshMaterials[id] || {}).name === sc.material);
        const groups = src.groups.filter(gr => gr.materialIndex === idx);
        if (idx >= 0 && groups.length) {
          g = new THREE.BufferGeometry();
          for (const [name, a] of Object.entries(src.attributes)) g.setAttribute(name, a);
          g.setIndex(src.index);
          for (const gr of groups) g.addGroup(gr.start, gr.count, 0);
        }
      }
      geos.set(gk, g);
    }
    const geo = geos.get(gk);
    if (!geo) continue;
    const live = screensMode === "on" || (screensMode === "auto" && sceneScreens.powered && sc.able);
    const id = live ? sc.on : sc.off;
    if (!live) off++;
    if (!id) continue;                                // (the game leaves this one dark)
    if (!mats.has(id)) {
      const mat = new THREE.MeshBasicMaterial({ map: screenTexture(id), side: THREE.DoubleSide, toneMapped: false,
        clippingPlanes: solidPlanes, transparent: !!sc.transparent, opacity: sc.transparent ? 0.85 : 1 });
      mats.set(id, mat);
    }
    const mesh = new THREE.Mesh(geo, [mats.get(id)]);
    const m = sc.m;
    mesh.matrixAutoUpdate = false;
    mesh.matrix.copy(m4.set(m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[8], m[9], m[10], m[11], 0, 0, 0, 1));
    mesh.userData.screen = true;
    screenGroup.add(mesh);
    drawn++;
  }
  design.add(screenGroup);
  if (note) note.textContent = drawn ? `${drawn} screen${drawn === 1 ? "" : "s"} drawn, ${off} offline. ` +
    (screensMode === "auto" ? (sceneScreens.powered ? "The blueprint has a working power source." : "The blueprint has no working power source: every screen is offline.") : "") : "";
  wakeRender();
}

// ---- stations (the owner, 2026-11-19: "I don't know where station 9 sits"): the hull's slices along its length as a
// stretch names them (/api/stations), highlighted by the View tab's filters: a list or ranges, a stretch's ranked
// cuts, the zones a stretch added, and a numbered ruler. The other two axes the same way, as a shipwright names them
// (the owner, 2026-11-19: "a similar term and way ... for the x and y axis"): buttock lines across the width,
// waterlines up the height, each highlighted from a list and numbered by a ruler. Settings are this browser's.
let stationGroup = null;
const stationCache = new Map();                       // src -> the /api/stations answer (a promise)
const stSettings = { list: link.get("stations") ?? stored("se-st-list", ""),   // (a link may set them: ?stations=4,9)
  cuts: (link.get("stcuts") ?? stored("se-st-cuts", "0")) === "1", zones: (link.get("stzones") ?? stored("se-st-zones", "0")) === "1",
  ruler: (link.get("struler") ?? stored("se-st-ruler", "0")) === "1",
  bl: link.get("buttocks") ?? stored("se-st-bl", ""), wl: link.get("waterlines") ?? stored("se-st-wl", ""),
  bruler: (link.get("stbruler") ?? stored("se-st-bruler", "0")) === "1",
  wruler: (link.get("stwruler") ?? stored("se-st-wruler", "0")) === "1" };
function stationList(text) {                          // "4, 9, -2..3" -> the stations
  const out = new Set();
  for (const part of String(text).split(/[,\s]+/).filter(Boolean)) {
    const m = part.match(/^(-?\d+)(?:\.\.|:)(-?\d+)$/);
    if (m) { const a = +m[1], b = +m[2]; for (let t = Math.min(a, b); t <= Math.max(a, b); t++) out.add(t); }
    else if (/^-?\d+$/.test(part)) out.add(+part);
  }
  return out;
}
function textSprite(text, colour, height) {
  const c = document.createElement("canvas"), ctx = c.getContext("2d");
  ctx.font = "bold 44px system-ui, sans-serif";
  const w = Math.ceil(ctx.measureText(text).width) + 28;
  c.width = w; c.height = 64;
  ctx.font = "bold 44px system-ui, sans-serif";
  ctx.fillStyle = "rgba(10, 12, 16, 0.78)"; ctx.fillRect(0, 0, w, 64);
  ctx.strokeStyle = colour; ctx.lineWidth = 4; ctx.strokeRect(2, 2, w - 4, 60);
  ctx.fillStyle = "#fff"; ctx.textBaseline = "middle"; ctx.fillText(text, 14, 34);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, depthTest: false, transparent: true }));
  s.scale.set(height * w / 64, height, 1);
  s.renderOrder = 10;
  return s;
}
function clearStations() {
  if (!stationGroup) return;
  scene.remove(stationGroup);
  stationGroup.traverse(o => { o.geometry?.dispose(); if (o.material) { o.material.map?.dispose(); o.material.dispose(); } });
  stationGroup = null;
}
async function drawStations() {
  clearStations();
  const note = document.getElementById("st-note");
  const listed = stationList(stSettings.list), bListed = stationList(stSettings.bl), wListed = stationList(stSettings.wl);
  if (!currentSrc || (!listed.size && !bListed.size && !wListed.size && !stSettings.cuts && !stSettings.zones &&
      !stSettings.ruler && !stSettings.bruler && !stSettings.wruler)) { if (note) note.textContent = ""; return; }
  const src = currentSrc;
  if (!stationCache.has(src)) stationCache.set(src, fetch("/api/stations?src=" + encodeURIComponent(src)).then(r => r.json()));
  const d = await stationCache.get(src);
  if (src !== currentSrc) return;
  clearStations();
  if (d.error) { if (note) note.textContent = d.error; return; }
  const k = "xyz".indexOf(d.axis), S = d.size, R = d.R, P = d.pos;
  const kw = "xyz".indexOf(d.width_axis ?? ""), ku = "xyz".indexOf(d.height_axis ?? "");
  const rowsOf = { [k]: d.stations, [kw]: d.buttocks || [], [ku]: d.waterlines || [] };
  const toScene = c => new THREE.Vector3(...[0, 1, 2].map(i => R[i][0] * c[0] * S + R[i][1] * c[1] * S + R[i][2] * c[2] * S + P[i]));
  const byT = new Map(d.stations.map(s => [s.t, s]));
  const all = d.stations.map(s => s.t), lo = Math.min(...all), hi = Math.max(...all);
  // the box of slices a..b (cell bounds) along an axis (the stations' by default), across the slices' own extent
  const boxOf = (a, b, pad = 0.5, ax = k) => {
    const ss = (rowsOf[ax] || []).filter(s => s.t >= a && s.t <= b);
    if (!ss.length) return null;
    const mn = [0, 1, 2].map(i => Math.min(...ss.map(s => s.lo[i]))), mx = [0, 1, 2].map(i => Math.max(...ss.map(s => s.hi[i])));
    mn[ax] = a; mx[ax] = b;
    const box = new THREE.Box3();
    for (const cx of [mn[0] - pad, mx[0] + pad]) for (const cy of [mn[1] - pad, mx[1] + pad]) for (const cz of [mn[2] - pad, mx[2] + pad]) box.expandByPoint(toScene([cx, cy, cz]));
    return box;
  };
  stationGroup = new THREE.Group();
  const up = designUp.clone().normalize();
  const slab = (a, b, colour, label, opacity = 0.22, ax = k) => {
    const box = boxOf(a, b, 0.5, ax);
    if (!box) return;
    const size = box.getSize(new THREE.Vector3()), mid = box.getCenter(new THREE.Vector3());
    const geo = new THREE.BoxGeometry(size.x, size.y, size.z);
    const m = new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity, depthWrite: false, side: THREE.DoubleSide }));
    m.position.copy(mid);
    m.renderOrder = 5;
    stationGroup.add(m);
    const e = new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: colour, transparent: true, opacity: 0.9, depthTest: false }));
    e.position.copy(mid);
    e.renderOrder = 6;
    stationGroup.add(e);
    if (label) {
      const s = textSprite(label, "#" + new THREE.Color(colour).getHexString(), S * 0.7);
      s.position.copy(mid).addScaledVector(up, Math.abs(size.dot(up)) / 2 + S * 0.8);
      stationGroup.add(s);
    }
  };
  const notes = [];
  if (stSettings.zones) {
    const zs = Object.entries(d.zones || {});
    zs.forEach(([z, [a, b]], i) => slab(a, b, [0xb07cff, 0xff7ce0, 0x7cd6ff, 0xffd27c][i % 4], `${z}: ${a}..${b}`, 0.12));
    notes.push(zs.length ? "zones: " + zs.map(([z, [a, b]]) => `${z} ${a}..${b}`).join(", ") : "no zones added by a stretch here");
  }
  if (stSettings.cuts) {
    (d.cuts || []).slice(0, 6).forEach((c, i) => slab(c.station, c.station, c.strict ? 0x5ad17a : 0xffb347, `${c.station} (#${i + 1})`));
    notes.push("best cuts: " + (d.cuts || []).slice(0, 6).map(c => c.station + (c.strict ? "" : "*")).join(", ") + " (* a block crosses it)");
  }
  const missing = [];
  for (const t of listed) { if (byT.has(t)) slab(t, t, 0x4aa3ff, "station " + t); else missing.push(t); }
  if (stSettings.ruler) {
    const under = boxOf(lo, hi, 0.5);
    const below = Math.min(under.min.dot(up), under.max.dot(up)) - S * 0.6;   // (under the whole hull)
    for (const t of all) {
      if (t % (all.length > 60 ? 5 : 1)) continue;
      const mid = boxOf(t, t, 0.5).getCenter(new THREE.Vector3());
      const s = textSprite(String(t), "#9aa4b2", S * 0.45);
      s.position.copy(mid).addScaledVector(up, below - mid.dot(up));
      stationGroup.add(s);
    }
  }
  // buttock lines and waterlines: highlighted from their lists; their rulers ahead of the bow (buttocks under the
  // hull's keel line, waterlines off its port side), so neither hides the stations' ruler under the hull
  const hullLo = [0, 1, 2].map(i => Math.min(...d.stations.map(s => s.lo[i]))), hullHi = [0, 1, 2].map(i => Math.max(...d.stations.map(s => s.hi[i])));
  const ahead = d.bow < 0 ? hullLo[k] - 1.6 : hullHi[k] + 1.6;
  const other = [];
  for (const [ax, set, ruler, colour, word, sign] of [[kw, bListed, stSettings.bruler, 0xe05ad1, "buttock", d.width_sign],
    [ku, wListed, stSettings.wruler, 0x2fc7b5, "waterline", d.height_sign]]) {
    if (ax < 0) continue;
    const rows = rowsOf[ax], have = new Set(rows.map(s => s.t)), miss = [];
    for (const t of set) { if (have.has(t)) slab(t, t, colour, word + " " + t, 0.22, ax); else miss.push(t); }
    if (ruler) {
      for (const s of rows) {
        if (s.t % (rows.length > 60 ? 5 : 1)) continue;
        const c = [0, 0, 0];
        c[ax] = s.t; c[k] = ahead;
        const across = ax === kw ? ku : kw;           // (buttocks under the keel line, waterlines off the port side)
        c[across] = ax === kw ? (d.height_sign > 0 ? hullLo[ku] - 1.2 : hullHi[ku] + 1.2)
          : (d.width_sign > 0 ? hullLo[kw] - 1.4 : hullHi[kw] + 1.4);
        const spr = textSprite(String(s.t), "#" + new THREE.Color(colour).getHexString(), S * 0.45);
        spr.position.copy(toScene(c));
        stationGroup.add(spr);
      }
    }
    if (set.size || ruler) {
      const ts = rows.map(s => s.t);
      other.push(`${word}s ${Math.min(...ts)} to ${Math.max(...ts)} along ${"xyz"[ax].toUpperCase()} (${sign < 0 ? "−" : "+"}${"xyz"[ax]} ` +
        `${ax === kw ? "starboard" : "up"})` + (miss.length ? ` (not in this hull: ${miss.join(", ")})` : ""));
    }
  }
  scene.add(stationGroup);
  if (note) note.textContent = `Stations ${lo} to ${hi} along ${d.axis.toUpperCase()}, the bow toward ${d.bow < 0 ? "−" : "+"}${d.axis}. ` +
    notes.concat(other).join("; ") + (missing.length ? `; not in this hull: ${missing.join(", ")}` : "");
  wakeRender();
}
function showStationSettings() {
  document.getElementById("st-list").value = stSettings.list;
  document.getElementById("st-cuts").checked = stSettings.cuts;
  document.getElementById("st-zones").checked = stSettings.zones;
  document.getElementById("st-ruler").checked = stSettings.ruler;
  document.getElementById("st-bl").value = stSettings.bl;
  document.getElementById("st-wl").value = stSettings.wl;
  document.getElementById("st-bruler").checked = stSettings.bruler;
  document.getElementById("st-wruler").checked = stSettings.wruler;
}

// ---- the game's look: complete models (their materials) shaded as the game's own shader does
// (read from the install: gameshader.py), with textures read from the game install by
// the server (/api/texture). Settings are this browser's.
function stored(k, d) { try { return localStorage.getItem(k) ?? d; } catch { return d; } }
function store(k, v) { try { localStorage.setItem(k, v); } catch { /* private window: not kept */ } }
let detail = +(link.get("detail") ?? stored("se-detail", "0"));   // the game's LOD: 0 full, 2 medium, 3 low
let texSize = +(link.get("tex") ?? stored("se-tex", "512"));     // 0: no textures
// screens (LCDs, cockpit and console displays) as the game draws them (screens.py): off (the models' placeholder
// material), auto (offline where the blueprint has no power or the block is switched off), on, offline
let screensMode = link.get("screens") ?? stored("se-screens", "auto");
let sceneScreens = null;                  // the shown scene's {screens, materials, powered}
let screenGroup = null;
const screenTex = new Map();              // texture id -> texture
// analysis on load: always, never, or only blueprints up to a block count (the owner, 2026-11-15)
let autoAnalyse = stored("se-auto-analyse", "limit"), autoLimit = +stored("se-auto-limit", "20000");
const texCache = new Map();
const pmrem = new THREE.PMREMGenerator(renderer);
let surround = link.get("surround") || stored("se-surround", "studio");   // studio, or space: the game's sky
const studioEnv = (() => {                            // reflections for metal: a sky-lit room, dark below
  const env = new THREE.Scene();
  const g = new THREE.SphereGeometry(10, 32, 16);
  const c = [];
  const pos = g.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const t = (pos.getY(i) / 10 + 1) / 2;
    c.push(0.08 + 0.75 * t * t, 0.09 + 0.78 * t * t, 0.1 + 0.85 * t * t);
  }
  g.setAttribute("color", new THREE.Float32BufferAttribute(c, 3));
  env.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.BackSide })));
  return pmrem.fromScene(env, 0.04).texture;
})();
let spaceSky = null;                                  // the game's sky: {cube, env}, loaded when first chosen
async function setSurroundings() {
  if (surround === "space") {
    if (!spaceSky) {
      const faces = await Promise.all([0, 1, 2, 3, 4, 5].map(async i => {
        const b = await (await fetch(`/api/sky?face=${i}&size=1024`)).blob();
        return createImageBitmap(b);
      }));
      const cube = new THREE.CubeTexture(faces);
      cube.colorSpace = THREE.SRGBColorSpace;
      cube.needsUpdate = true;
      spaceSky = { cube, env: pmrem.fromCubemap(cube).texture };
      wakeRender(3000);
    }
    scene.background = spaceSky.cube;
    scene.environment = spaceSky.env;
  } else {
    scene.background = new THREE.Color(0x15181c);
    scene.environment = studioEnv;
  }
}
scene.environment = studioEnv;
setSurroundings().catch(() => { surround = "studio"; setSurroundings(); });

function gameTexture(path, srgb, size = texSize) {
  const k = path + "|" + size;
  if (texCache.has(k)) return texCache.get(k);
  const t = new THREE.Texture();
  t.flipY = false;                                    // the game's UVs start at the image's top
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  fetch(`/api/texture?path=${encodeURIComponent(path)}&size=${size}`)
    .then(r => r.ok ? r.blob() : null)
    // the channels are data (metalness, gloss, paint mask in alpha): no premultiplying, no colour management
    .then(b => b && createImageBitmap(b, { premultiplyAlpha: "none", colorSpaceConversion: "none" }))
    .then(img => { if (img) { t.image = img; t.needsUpdate = true; wakeRender(); } })
    .catch(() => {});
  texCache.set(k, t);
  return t;
}

const PAINT_GLSL = await fetch("/api/paint-shader").then(r => r.ok ? r.text() : null).catch(() => null) ??
  "vec3 ColorizeGray(vec3 c, vec3 paint, float share) { return c; }\n" +
  "float RemoveMetalnessFromColoring(float metal, float share) { return share; }\n";
const SE_GLSL = `
uniform sampler2D seMask;
uniform vec3 seMul;
uniform float seEmis;
` + PAINT_GLSL;

// The game's material on three's standard (physically based) one: colour-metal on map, normal-gloss on normalMap,
// extensions (ao, emissive, paint mask) on emissiveMap and aoMap. The paint is the block's ColorMaskHSV, carried
// in the instance colour, applied by the game's own shader functions (/api/paint-shader reads them from the install).
function gameShader(shader, f) {
  shader.uniforms.seMask = { value: f.mask };
  shader.uniforms.seMul = { value: new THREE.Vector3(...(f.mul || [1, 1, 1])) };
  shader.uniforms.seEmis = { value: f.emis ?? 1 };
  if (f.pattern) {
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", "#include <common>\nattribute vec2 seOffset;")
      .replace("#include <uv_vertex>", `#include <uv_vertex>
#ifdef USE_MAP
  vMapUv += seOffset;
#endif
#ifdef USE_NORMALMAP
  vNormalMapUv += seOffset;
#endif
#ifdef USE_EMISSIVEMAP
  vEmissiveMapUv += seOffset;
#endif
#ifdef USE_AOMAP
  vAoMapUv += seOffset;
#endif`);
  }
  shader.fragmentShader = shader.fragmentShader
    .replace("#include <common>", "#include <common>\n" + SE_GLSL)
    .replace("#include <map_fragment>", `
  vec3 seBase = vec3(0.2789);                        // the game's paintable grey (sRGB 144), untextured
  float seMetal = 0.0, sePaint = 1.0;
#ifdef USE_MAP
  vec4 seCm = texture2D(map, vMapUv);
  seBase = seCm.rgb;
  ${f.metal ? "seMetal = seCm.a;" : ""}
  sePaint = ${f.add ? "texture2D(emissiveMap, vEmissiveMapUv).a" : "0.0"};
#endif
  ${f.mask ? "if (texture2D(seMask, vMapUv).r < 0.5) discard;" : ""}
  ${f.metalPaint ? "" : "sePaint = RemoveMetalnessFromColoring(seMetal, sePaint);"}
#ifdef USE_COLOR
  seBase = ColorizeGray(seBase, vColor, sePaint);
#endif
  diffuseColor.rgb *= seBase * seMul;`)
    .replace("#include <color_fragment>", "")
    .replace("#include <metalnessmap_fragment>", "float metalnessFactor = " + (f.textured ? "seMetal" : "metalness") + ";")
    .replace("#include <roughnessmap_fragment>", "float roughnessFactor = " +
      (f.gloss ? "clamp(1.0 - texture2D(normalMap, vNormalMapUv).a, 0.04, 1.0)" : "roughness") + ";")
    .replace("#include <emissivemap_fragment>", f.add ?
      // the part's colour (its texture times its
      // state's ColorMul) glowing by the add map's emissive mask times the state's emissivity
      `totalEmissiveRadiance = diffuseColor.rgb * seEmis * ${SE_GLOW.toFixed(2)} * max(texture2D(emissiveMap, vEmissiveMapUv).g - 1.0 / 255.0, 0.0);` : "");
  dropBackFacesOnCut(shader);
}

// one material a game material, skin, design load, pass (solid, or the cutaway's faded side) and emissive state. A
// skin swaps textures by material name (the game's AssetModifiers) and may let paint cover metal. emit: the block's
// named emissive parts as the game lights them ({material name: [r, g, b, emissivity]}: look.py); a material
// it doesn't name keeps the game's default, its own colour at full emissivity (MyModelProperties).
const SE_GLOW = 1.6;                                  // the emissive glow's strength (the game's bloom emissiveness)
function emitOf(v) {                                  // a key's emissive parts for the Screens setting
  if (!v.emit || screensMode === "off") return null;
  return v.emit[screensMode] ?? v.emit.auto ?? null;
}
let gameMats = new Map();
let sceneSkins = {};
function gameMaterial(id, faded, pattern = false, skin = "", emit = null) {
  const md = meshMaterials[id] || { technique: "MESH", textures: {} };
  const part = emit && emit[md.name];                 // (this material a named emissive part of the block)
  const k = id + (faded ? "f" : "s") + (pattern ? "p" : "") + "|" + skin + (part ? "|" + part.join(",") : "");
  if (gameMats.has(k)) return gameMats.get(k);
  const sk = sceneSkins[skin];
  const tx = texSize ? Object.assign({}, md.textures, sk?.textures?.[md.name] || {}) : {};
  const cm = tx.ColorMetalTexture || tx.DiffuseTexture, ng = tx.NormalGlossTexture || tx.NormalTexture;
  const add = tx.AddMapsTexture, am = tx.AlphamaskTexture, tech = md.technique;
  const glass = tech === "GLASS", holo = tech === "HOLO", decal = tech.startsWith("DECAL");
  const screen = screensMode !== "off" && !!sceneScreens && sceneScreens.materials.includes(md.name);
  const mat = new THREE.MeshStandardMaterial({ side: THREE.DoubleSide, roughness: 0.55, metalness: 0.1,
    clippingPlanes: faded ? fadedPlanes : solidPlanes });
  if (faded) Object.assign(mat, { transparent: true, opacity: fadeOpacity, depthWrite: true, clipIntersection: true });
  // an armour pattern is an atlas (16 x 8 cells on a large light armour face): fetched larger, so a cell keeps detail
  const size = pattern ? Math.min(4096, texSize * 8) : texSize;
  if (cm) mat.map = gameTexture(cm, true, size);
  if (ng) mat.normalMap = gameTexture(ng, false, size);
  if (add) { mat.emissiveMap = mat.aoMap = gameTexture(add, false, size); mat.emissive.setRGB(1, 1, 1); }
  if (glass) Object.assign(mat, { transparent: true, opacity: faded ? fadeOpacity : 0.3, depthWrite: false, roughness: 0.05, metalness: 0.0 });
  if (holo) Object.assign(mat, { transparent: true, opacity: 0.25, depthWrite: false });
  if (decal) Object.assign(mat, { polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -4 });
  const f = { textured: !!cm, metal: !!tx.ColorMetalTexture, gloss: !!tx.NormalGlossTexture, add: !!add,
    mask: am ? gameTexture(am, false) : null, pattern, metalPaint: !!sk?.metal,
    mul: part ? part.slice(0, 3) : [1, 1, 1], emis: part ? part[3] : 1 };
  if (screen) mat.visible = false;                    // a screen area: drawn apart, with its own texture (drawScreens)
  mat.onBeforeCompile = shader => gameShader(shader, f);
  mat.customProgramCacheKey = () => ["se", f.textured, f.metal, f.gloss, f.add, !!f.mask, f.pattern, f.metalPaint].join();
  (faded ? fadedMats : solidMats).push(mat);
  gameMats.set(k, mat);
  return mat;
}

// ---- cutaway: one plane per axis. The design is drawn twice: solid, with the cut side clipped away, and
// faded, with only the cut side kept. A fragment is clipped on the negative side of any plane in a list;
// with clipIntersection only where it is on the negative side of all of them (so the faded pass keeps
// exactly what the solid pass removes).
const AXES = ["x", "y", "z"];
const AXIS_VEC = { x: new THREE.Vector3(1, 0, 0), y: new THREE.Vector3(0, 1, 0), z: new THREE.Vector3(0, 0, 1) };
const cut = {};
for (const a of AXES) {
  cut[a] = { on: false, pos: 0, flip: false, solid: new THREE.Plane(), faded: new THREE.Plane(), helper: null };
}
const solidPlanes = [];               // shared by every solid material
const fadedPlanes = [];               // shared by every faded material
let fadeOpacity = 0.1;
let followCamera = true;
let showPlanes = true;
const solidMats = [], fadedMats = [], fadedMeshes = [];
let bounds = new THREE.Box3(new THREE.Vector3(-10, -10, -10), new THREE.Vector3(10, 10, 10));

// Plane positions snap to quarter metres: every place a cut can mean something. Blocks are centred on whole cells,
// so a small-grid cell (0.5 m) has its centre at 0.5k and its faces at 0.25 + 0.5k; a large-grid cell (2.5 m, five
// small ones) its centre at 2.5k and its faces at 1.25 + 2.5k. All are multiples of 0.25. A cut on a face separates
// whole cells; a cut on a centre halves a row of them, which is where an odd mirror plane lies (the OFSV III's
// left-right and up-down planes run through the middle of its centre row; its fore-aft plane lies between two rows).
const SNAP = 0.25, SNAP_AT = 0;
const snap = v => Math.round((v - SNAP_AT) / SNAP) * SNAP + SNAP_AT;
const snapDown = v => Math.floor((v - SNAP_AT) / SNAP) * SNAP + SNAP_AT;
const snapUp = v => Math.ceil((v - SNAP_AT) / SNAP) * SNAP + SNAP_AT;
// Two faces share a cut face: the kept block's outer face and the cut block's inner one. The planes sit
// CUT_EPS beyond the face, so both land in the solid pass and neither in the faded one; the solid pass then
// drops back faces within FACE_BAND of a plane, which leaves only the kept block's outer face (no flicker).
const CUT_EPS = 0.005, FACE_BAND = 0.02;
function dropBackFacesOnCut(shader) {
  shader.fragmentShader = shader.fragmentShader.replace("#include <clipping_planes_fragment>", `#include <clipping_planes_fragment>
#if NUM_CLIPPING_PLANES > 0
  if (!gl_FrontFacing) {
    for (int i = 0; i < NUM_CLIPPING_PLANES; i++) {
      if (abs(dot(vClipPosition, clippingPlanes[i].xyz) - clippingPlanes[i].w) < ${FACE_BAND.toFixed(4)}) discard;
    }
  }
#endif`);
}

function orientPlanes() {
  // the faded side is the side facing the camera (or the pinned side); the solid pass keeps the other side
  for (const a of AXES) {
    const c = cut[a];
    let side = c.flip ? -1 : 1;
    if (followCamera) side = camera.position[a] >= c.pos ? 1 : -1;
    const at = c.pos + side * CUT_EPS;                                        // just past the face, faded side
    c.solid.set(AXIS_VEC[a].clone().multiplyScalar(-side), side * at);       // keeps side*(p - at) <= 0
    c.faded.set(AXIS_VEC[a].clone().multiplyScalar(side), -side * at);       // keeps side*(p - at) >= 0
  }
}

function applyCutaway() {
  solidPlanes.length = 0;
  fadedPlanes.length = 0;
  for (const a of AXES) {
    if (cut[a].on) { solidPlanes.push(cut[a].solid); fadedPlanes.push(cut[a].faded); }
  }
  const any = solidPlanes.length > 0;
  for (const m of solidMats) m.needsUpdate = true;
  for (const m of fadedMats) { m.opacity = fadeOpacity; m.needsUpdate = true; }
  for (const im of fadedMeshes) im.visible = any && fadeOpacity > 0;
  for (const a of AXES) {
    const c = cut[a];
    if (c.helper) { scene.remove(c.helper); c.helper = null; }
    if (c.on && showPlanes) {
      // the plane's outline: a rectangle spanning the design on the other two axes, with a faint fill
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(4 * 3), 3));
      const line = new THREE.LineLoop(g, new THREE.LineBasicMaterial({ color: 0xd2a23a, transparent: true, opacity: 0.7 }));
      const fillGeo = new THREE.BufferGeometry();
      fillGeo.setAttribute("position", g.getAttribute("position"));
      fillGeo.setIndex([0, 1, 2, 0, 2, 3]);
      const fillMesh = new THREE.Mesh(fillGeo, new THREE.MeshBasicMaterial({ color: 0xd2a23a, transparent: true,
        opacity: 0.05, depthWrite: false, side: THREE.DoubleSide }));
      c.helper = new THREE.Group();
      c.helper.add(line, fillMesh);
      c.helper.userData.geo = g;
      scene.add(c.helper);
      placeOutline(a);
    }
  }
  orientPlanes();
}

function placeOutline(a) {
  const c = cut[a];
  if (!c.helper) return;
  const [u, v] = AXES.filter(b => b !== a);
  const pad = 0.04 * bounds.getSize(new THREE.Vector3()).length();
  const lo = bounds.min, hi = bounds.max;
  const corners = [[lo[u] - pad, lo[v] - pad], [hi[u] + pad, lo[v] - pad], [hi[u] + pad, hi[v] + pad], [lo[u] - pad, hi[v] + pad]];
  const pos = c.helper.userData.geo.getAttribute("position");
  corners.forEach(([cu, cv], i) => {
    const p = { x: 0, y: 0, z: 0 };
    p[a] = c.pos; p[u] = cu; p[v] = cv;
    pos.setXYZ(i, p.x, p.y, p.z);
  });
  pos.needsUpdate = true;
  c.helper.userData.geo.computeBoundingSphere();
}

function setupCutawayControls() {
  for (const a of AXES) {
    const box = document.getElementById("cut-" + a), pos = document.getElementById("pos-" + a);
    const val = document.getElementById("val-" + a), flip = document.getElementById("flip-" + a);
    box.addEventListener("change", () => { cut[a].on = box.checked; applyCutaway(); });
    pos.addEventListener("input", () => {
      cut[a].placed = true;
      cut[a].pos = parseFloat(pos.value);
      val.value = cut[a].pos.toFixed(2);
      orientPlanes();
      placeOutline(a);
    });
    // the typed value: any position (the slider shows it within the design's span)
    val.addEventListener("input", () => {
      const v = parseFloat(val.value);
      if (isNaN(v)) return;
      cut[a].placed = true;
      cut[a].pos = snap(v);                        // the field keeps what's typed until it's committed
      pos.value = cut[a].pos;
      orientPlanes();
      placeOutline(a);
    });
    val.addEventListener("change", () => { val.value = cut[a].pos.toFixed(2); });
    val.addEventListener("keydown", e => { if (e.key === "Enter" && !cut[a].on) { box.checked = true; cut[a].on = true; applyCutaway(); } });
    flip.addEventListener("click", () => {
      cut[a].flip = !cut[a].flip;
      flip.setAttribute("aria-pressed", cut[a].flip);
      orientPlanes();
    });
  }
  const fadeSlider = document.getElementById("cut-fade"), fadeField = document.getElementById("val-fade");
  const setFade = (v, from) => {
    if (isNaN(v)) return;
    fadeOpacity = Math.min(1, Math.max(0, v));
    if (from !== fadeSlider) fadeSlider.value = fadeOpacity;
    if (from !== fadeField) fadeField.value = fadeOpacity.toFixed(2);
    for (const m of fadedMats) m.opacity = fadeOpacity;                 // live: no rebuild needed
    const any = solidPlanes.length > 0;
    for (const im of fadedMeshes) im.visible = any && fadeOpacity > 0;
  };
  fadeSlider.addEventListener("input", () => setFade(parseFloat(fadeSlider.value), fadeSlider));
  fadeField.addEventListener("input", () => setFade(parseFloat(fadeField.value), fadeField));
  fadeField.addEventListener("change", () => { fadeField.value = fadeOpacity.toFixed(2); });
  document.getElementById("cut-auto").addEventListener("change", e => {
    followCamera = e.target.checked;
    for (const a of AXES) document.getElementById("flip-" + a).disabled = followCamera;
    orientPlanes();
  });
  document.getElementById("cut-show").addEventListener("change", e => { showPlanes = e.target.checked; applyCutaway(); });
  for (const a of AXES) document.getElementById("flip-" + a).disabled = followCamera;
}

function rangeCutaway(keep = false) {
  // the sliders span the loaded design, each plane starting at its middle (switching between the source and
  // the generated ship, `keep`: the planes stay where they are)
  bounds = new THREE.Box3().setFromObject(design);
  if (bounds.isEmpty()) return;
  for (const a of AXES) {
    const pos = document.getElementById("pos-" + a);
    pos.min = snapDown(bounds.min[a]);             // on the lattice, so the slider's steps are cell faces
    pos.max = snapUp(bounds.max[a]);
    if (!keep) { cut[a].pos = snap((bounds.min[a] + bounds.max[a]) / 2); cut[a].placed = false; }
    pos.value = cut[a].pos;
    document.getElementById("val-" + a).value = cut[a].pos.toFixed(2);
  }
  if (keep) { applyCutaway(); return; }
  // a cutaway preset from the URL: &cut=x (at the middle) or &cut=x:1.5,z:-3 (metres)
  const preset = new URLSearchParams(location.search).get("cut");
  if (preset) {
    for (const part of preset.split(",")) {
      const [a, v] = part.split(":");
      if (!AXES.includes(a)) continue;
      cut[a].on = true;
      document.getElementById("cut-" + a).checked = true;
      if (v !== undefined && !isNaN(parseFloat(v))) {
        cut[a].pos = snap(parseFloat(v));
        document.getElementById("pos-" + a).value = cut[a].pos;
        document.getElementById("val-" + a).value = cut[a].pos.toFixed(2);
      }
    }
  }
  applyCutaway();
}

function resize() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / Math.max(h, 1);
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);

// The design's own up and forward (analyze/frame.py), in the scene's axes: the camera orbits around its up, so a
// design built on its side or upside down in its grid stands upright, and the orbit stops at its poles.
const designUp = new THREE.Vector3(0, 1, 0), designFwd = new THREE.Vector3(0, 0, -1);
function setDesignFrame(f) {
  const up = new THREE.Vector3(...(f?.up || [0, 1, 0])).normalize();
  const fwd = new THREE.Vector3(...(f?.forward || [0, 0, -1])).normalize();
  const changed = !up.equals(designUp);
  designUp.copy(up);
  designFwd.copy(fwd);
  camera.up.copy(up);
  controls._quat.setFromUnitVectors(camera.up, new THREE.Vector3(0, 1, 0));
  controls._quatInverse.copy(controls._quat).invert();
  if (gridHelper) placeGrid();
  return changed;
}

function placeGrid() {                    // the cell grid under the design, square to its up
  const box = new THREE.Box3().setFromObject(design);
  gridHelper.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), designUp);
  if (box.isEmpty()) { gridHelper.position.set(0, 0, 0); return; }
  const c = box.getCenter(new THREE.Vector3()), half = box.getSize(new THREE.Vector3()).multiplyScalar(0.5);
  const below = Math.abs(designUp.x) * half.x + Math.abs(designUp.y) * half.y + Math.abs(designUp.z) * half.z;
  gridHelper.position.copy(c).addScaledVector(designUp, -below);
}

function frame() {
  const box = new THREE.Box3().setFromObject(design);
  if (box.isEmpty()) return;
  const c = box.getCenter(new THREE.Vector3());
  const r = box.getSize(new THREE.Vector3()).length() / 2;
  controls.target.copy(c);
  // a three-quarter view from behind and above, in the design's own frame (right, up, back); a link may name
  // another (&view=front-left-bottom: any of front/back, left/right, top/bottom, joined by "-")
  const right = new THREE.Vector3().crossVectors(designFwd, designUp).normalize();
  const view = (new URLSearchParams(location.search).get("view") || "back-right-top").toLowerCase().split("-");
  const along = (pos, neg, w) => view.includes(pos) ? w : view.includes(neg) ? -w : 0;
  let off = new THREE.Vector3().addScaledVector(right, along("right", "left", 1.2))
    .addScaledVector(designUp, along("top", "bottom", 0.8)).addScaledVector(designFwd, along("front", "back", 1.6));
  if (off.lengthSq() < 1e-6) off.copy(right).multiplyScalar(1.2).addScaledVector(designUp, 0.8).addScaledVector(designFwd, -1.6);
  off.setLength(r * Math.hypot(1.2, 0.8, 1.6));
  camera.position.copy(c).add(off);
  const zoom = +new URLSearchParams(location.search).get("zoom");   // &zoom=N: N times nearer (below 1: farther)
  if (zoom > 0 && zoom !== 1) camera.position.lerp(c, 1 - 1 / zoom);
  camera.near = Math.max(r / 500, 0.05);
  camera.far = r * 50;
  camera.updateProjectionMatrix();
}

async function fetchMeshes(keys) {
  const want = keys.filter(k => !meshCache.has(k + "|" + detail));
  for (let i = 0; i < want.length; i += 60) {          // in batches, to keep URLs short
    const part = want.slice(i, i + 60);
    const res = await fetch("/api/meshes?lod=" + detail + "&keys=" + encodeURIComponent(part.join(",")));
    const listed = res.headers.get("X-Mesh-Format");  // (the Python server's: what's in the body is told in headers)
    const index = JSON.parse(res.headers.get("X-Mesh-Index") || "{}");
    if (listed !== "1" && (listed === "2" || !res.headers.has("X-Mesh-Index"))) {   // complete models: normals, uvs, one group a material
      const buf = await res.arrayBuffer();
      let at = 0, nv = +res.headers.get("X-Mesh-Vertices"), materials = null;
      if (listed) materials = JSON.parse(res.headers.get("X-Mesh-Materials") || "{}");
      else {                                          // the body's head: its length, then what's in the rest
        const n = new Uint32Array(buf, 0, 1)[0], head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n)));
        at = 4 + n; nv = head.vertices; materials = head.materials;
        Object.assign(index, head.index);
      }
      Object.assign(meshMaterials, materials);
      const verts = new Float32Array(buf, at, nv * 8), inds = new Uint32Array(buf, at + nv * 32);
      for (const [k, b] of Object.entries(index)) {
        const [va, vn] = b.v, [ia, n] = b.i;
        const inter = new THREE.InterleavedBuffer(verts.slice(va * 8, (va + vn) * 8), 8);
        const g = new THREE.BufferGeometry();
        g.setAttribute("position", new THREE.InterleavedBufferAttribute(inter, 3, 0));
        g.setAttribute("normal", new THREE.InterleavedBufferAttribute(inter, 3, 3));
        g.setAttribute("uv", new THREE.InterleavedBufferAttribute(inter, 2, 6));
        g.setIndex(new THREE.BufferAttribute(inds.slice(ia, ia + n), 1));
        const ids = [...new Set(b.parts.map(p => p[0]))];   // the block's materials, in group order
        b.parts.forEach(([m, first, count]) => g.addGroup(first, count, ids.indexOf(m)));
        g.userData.matIds = ids;
        g.userData.smooth = true;                          // the game's own normals
        g.userData.parts = b.parts;
        meshCache.set(k + "|" + detail, g);
      }
      continue;
    }
    const data = new Float32Array(await res.arrayBuffer());
    for (const [k, [at, n]] of Object.entries(index)) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(data.slice(at * 3, (at + n) * 3), 3));
      g.computeVertexNormals();
      meshCache.set(k + "|" + detail, g);
    }
  }
}

function clearDesign() {
  scene.remove(design);
  design.traverse(o => { if (o.isInstancedMesh) { [].concat(o.material).forEach(m => m.dispose()); o.dispose(); } });
  gameMats = new Map();
  design = new THREE.Group();
  scene.add(design);
  solidMats.length = 0;
  fadedMats.length = 0;
  fadedMeshes.length = 0;
}

// ---- analysis overlay (phase 1): rooms by label, drawn through the hull, and the design's frame
const ROOM_COLOURS = { hall: 0x6fa6e6, bridge: 0xd2a23a, "auxiliary controls": 0xead27a, quarters: 0x9c7ae0, airlock: 0xe06a5a, "manual airlock": 0xe8958a, bathroom: 0x5ac8c8,
  medbay: 0xe07aa8, galley: 0xe0a05a, engineering: 0x8fbf5a, production: 0x5a9c6f, "cargo hold": 0xb08a5a,
  hangar: 0x7a8ca0, "crew module": 0xc98ad6, "locker room": 0x7ab8a0, washroom: 0x7ad0e0, maintenance: 0x8a8a70,
  "maintenance access": 0x9a9a80, "ladder shaft": 0xa0a8b8, "lift shaft": 0xb0a0c8, "docking bay": 0xa6b8cc, "open hangar": 0x8fa6c4, "landing pad": 0xb8ad78, "exterior deck": 0x7fb0a8, "drilling rig": 0xc9773a, "welding rig": 0xd99a4a, "grinding rig": 0xb8653a, farm: 0x6fcf6f, lab: 0x5aa0e0, office: 0xc0b070, armory: 0xa05a5a, passage: 0x9098a0 };
let overlay = new THREE.Group();
scene.add(overlay);
let roomsGroup = null, frameGroup = null, currentSrc = null;
let designReady = Promise.resolve();      // the Build panel of the source being loaded (loadDesign)
let shownStamp = 0;                       // when the shown blueprint was loaded: a rebuilt file at the same path is new

// The analysis of each view, kept so switching between the source and the generated ship doesn't redo it: the
// source's under its own key, a generated ship's under its source and the generation's count (a regeneration is
// a new analysis; tweaking settings isn't). Only loading another source clears it.
const analysisCache = new Map();
let viewKey = null;                       // the shown view's analysis key
let shownAnalysis = null;                 // the analysis the overlay shows ({text, overlay})
// Zones selected (by a click in the render or on the legend): only they are highlighted and, with the zone
// cutaway, kept. Kept as descriptors (label and cells), so the source's and the generated ship's zones match
// by label and overlap; a selected zone missing from one view is simply absent there.
let zoneSel = [];
let zoneMeshes = [];                      // the shown overlay's zone meshes, each with userData.zone {label, cells}

function cellKey(v) { return v.map(x => Math.round(x * 4) / 4).join(","); }

function zoneMatch(z, d) {               // a view's zone against a selected zone's descriptor
  if (z.label !== d.label) return false;
  let n = 0;
  for (const k of z.keys) if (d.keys.has(k)) n++;
  return n >= 0.3 * Math.min(z.keys.size, d.keys.size);
}

function selectedHere() {                // the shown view's zones that are selected (all of them when none are)
  const zs = zoneMeshes.map(m => m.userData.zone);
  if (!zoneSel.length) return zs;
  return zs.filter(z => zoneSel.some(d => zoneMatch(z, d)));
}

function clearOverlay() {
  overlay.traverse(o => { if (o.geometry && !o.userData.sharedGeo) o.geometry.dispose(); if (o.material) o.material.dispose(); });
  scene.remove(overlay);
  overlay = new THREE.Group();
  scene.add(overlay);
  roomsGroup = frameGroup = null;
  document.getElementById("axis-legend").hidden = true;
  zoneMeshes = [];
  document.getElementById("room-legend").innerHTML = "";
  planOutline(null);
  if (typeof outlineCells === "function") outlineCells(null);
}

function drawOverlay(ov) {
  clearOverlay();
  roomsGroup = new THREE.Group();
  const box = new THREE.BoxGeometry(ov.cell * 0.92, ov.cell * 0.92, ov.cell * 0.92);
  const m4 = new THREE.Matrix4();
  ov.rooms.forEach((r, i) => {                 // one mesh per zone: each can be picked
    const colour = ROOM_COLOURS[r.label] ?? 0xbbbbbb;
    const mat = new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.32, depthTest: false, depthWrite: false });
    const im = new THREE.InstancedMesh(box, mat, r.cells.length);
    r.cells.forEach((c, k) => im.setMatrixAt(k, m4.makeTranslation(c[0], c[1], c[2])));
    im.renderOrder = 3;
    im.userData.sharedGeo = true;
    im.userData.zone = { label: r.label, index: i, room: r.room, deck: r.deck, cells: r.cells, keys: new Set(r.cells.map(cellKey)) };
    roomsGroup.add(im);
    zoneMeshes.push(im);
  });
  box.userData = {};
  roomsGroup.userData.box = box;
  roomsGroup.visible = document.getElementById("show-rooms").checked;
  overlay.add(roomsGroup);
  if (ov.frame) {
    const f = ov.frame, c = new THREE.Vector3(...f.centre);
    const r = bounds.getSize(new THREE.Vector3()).length() / 2;
    frameGroup = new THREE.Group();
    frameGroup.add(new THREE.ArrowHelper(new THREE.Vector3(...f.forward), c, r * 0.9, 0xff5a36, r * 0.12, r * 0.06));
    frameGroup.add(new THREE.ArrowHelper(new THREE.Vector3(...f.up), c, r * 0.5, 0x6fcf6f, r * 0.08, r * 0.04));
    // the mirror plane: a rectangle through the mirror point, spanning the design on the other two axes
    const n = new THREE.Vector3(...f.mirror_normal), p = new THREE.Vector3(...f.mirror_point);
    const ax = Math.abs(n.x) > 0.5 ? "x" : Math.abs(n.y) > 0.5 ? "y" : "z";
    const [u, v] = AXES.filter(b => b !== ax), lo = bounds.min, hi = bounds.max;
    const pts = [[lo[u], lo[v]], [hi[u], lo[v]], [hi[u], hi[v]], [lo[u], hi[v]]].map(([a, b]) => {
      const q = { x: 0, y: 0, z: 0 }; q[ax] = p[ax]; q[u] = a; q[v] = b; return new THREE.Vector3(q.x, q.y, q.z);
    });
    const g = new THREE.BufferGeometry().setFromPoints(pts);
    frameGroup.add(new THREE.LineLoop(g, new THREE.LineBasicMaterial({ color: 0x6fa6e6, transparent: true, opacity: 0.8 })));
    frameGroup.traverse(o => { if (o.material) { o.material.depthTest = false; o.renderOrder = 4; } });
    frameGroup.visible = document.getElementById("show-frame").checked;
    overlay.add(frameGroup);
    showAxisLegend(f);
  }
  overlay.userData.cell = ov.cell;
  applyZones();
}

function applyZones() {                   // highlight the selection, fill the legend, and cut away outside it
  const sel = new Set(selectedHere());
  for (const m of zoneMeshes) m.visible = sel.has(m.userData.zone);
  const legend = document.getElementById("room-legend");
  legend.innerHTML = "";
  const byLabel = new Map();
  for (const m of zoneMeshes) {
    const z = m.userData.zone, e = byLabel.get(z.label) || { cells: 0, n: 0, on: 0 };
    e.cells += z.cells.length; e.n += 1; e.on += sel.has(z) && zoneSel.length ? 1 : 0;
    byLabel.set(z.label, e);
  }
  for (const [label, e] of byLabel) {
    const sp = document.createElement("button");
    sp.className = "zone" + (e.on ? " on" : "");
    sp.style.setProperty("--c", "#" + (ROOM_COLOURS[label] ?? 0xbbbbbb).toString(16).padStart(6, "0"));
    sp.textContent = `${label} (${e.cells}${e.n > 1 ? ` · ${e.n} areas` : ""})`;
    sp.title = e.on ? `${e.on} of its areas selected: click to clear them` : "Select every area with this label";
    sp.addEventListener("click", () => toggleLabel(label));
    legend.appendChild(sp);
  }
  if (zoneSel.length) {
    const clr = document.createElement("button");
    clr.className = "zone clear";
    clr.textContent = `Clear selection (${zoneSel.length})`;
    clr.addEventListener("click", () => { zoneSel = []; applyZones(); });
    legend.appendChild(clr);
  }
  applyZoneCut();
  roomCorrectUI();
  roomTableMarks();
  sharePublish("view");
}

// ---- sortable tables: a click on a column's heading sorts by it (again: the other way; a third time: as listed).
// Numbers sort as numbers ("12.5 MW", "7 min" too); a table refilled keeps its sort.
const sortState = new WeakMap();
function cellValue(td) {
  const t = (td ? td.textContent : "").trim();
  const m = /^-?\d+(\.\d+)?/.exec(t.replace(/,/g, ""));
  return m ? parseFloat(m[0]) : t.toLowerCase();
}
function resort(table) {
  const st = sortState.get(table);
  const rows = [...table.rows].filter(r => !r.querySelector("th"));
  if (!rows.length) return;
  const body = rows[0].parentNode;
  if (!st) return;
  if (!table._listed) table._listed = new Map();
  rows.forEach((r, i) => { if (!table._listed.has(r)) table._listed.set(r, i); });
  const sorted = st.dir === 0 ? rows.sort((a, b) => table._listed.get(a) - table._listed.get(b)) : rows.sort((a, b) => {
    const x = cellValue(a.cells[st.col]), y = cellValue(b.cells[st.col]);
    const c = typeof x === "number" && typeof y === "number" ? x - y : typeof x === "number" ? -1 : typeof y === "number" ? 1 : String(x).localeCompare(String(y));
    return st.dir * c;
  });
  for (const r of sorted) body.appendChild(r);
  const ths = [...table.querySelectorAll("th")];
  ths.forEach((th, i) => th.setAttribute("aria-sort", st.dir && i === st.col ? (st.dir > 0 ? "ascending" : "descending") : "none"));
}
document.addEventListener("click", e => {
  const th = e.target.closest && e.target.closest("th");
  const table = th && th.closest("table");
  if (!table || !(table.classList.contains("sortable") || table.closest("#stats-body"))) return;
  const col = [...th.parentNode.children].indexOf(th), st = sortState.get(table);
  table._listed = new Map();                              // the order as listed now is "unsorted"
  [...table.rows].filter(r => !r.querySelector("th")).forEach((r, i) => table._listed.set(r, i));
  const dir = !st || st.col !== col ? 1 : st.dir === 1 ? -1 : st.dir === -1 ? 0 : 1;
  sortState.set(table, { col, dir });
  resort(table);
});

// ---- the Stats tab (analyze/stats.py): what the design can do, drawn as small SVG charts. Colours: the load cases
// are ordered (empty to heaviest), so one blue light to dark; two series (with air, airless) take the first two
// categorical hues. Every value is also in the table below the charts, and on hover.
const LOAD_BLUES = ["#b7d3f6", "#86b6ef", "#5598e7", "#2a78d6", "#1c5cab"];   // contrast on the panel 10.5 to 2.4:1
const PAIR = ["#3987e5", "#d95926"];
// status: reserved for a scenario's state, always with an icon and a word (validated with the palette's status steps)
const STATUS = { covered: ["good", "#0ca30c", "✓ covered"], batteries: ["warning", "#fab219", "⚠ on batteries"],
  "brown-out": ["critical", "#d03b3b", "✕ brown-out"] };
function dur(sec) {
  if (sec === null || sec === undefined) return "-";
  return sec < 120 ? `${sec.toFixed(0)} s` : sec < 7200 ? `${(sec / 60).toFixed(1)} min` : `${(sec / 3600).toFixed(1)} h`;
}
// the budget: a bar a scenario (its draw), coloured by its state, against two lines: the producers' output and the
// output with the batteries
function budgetChart(host, budget, out, withBat) {
  host.textContent = "";
  const W = 300, rowH = 20, L = 96, R = 8, top = 26, H = top + budget.length * rowH + 4;
  const max = niceMax(Math.max(withBat, ...budget.map(b => b.draw)) * 1.05);
  const x = v => L + (W - L - R) * v / max;
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "power draw by scenario against the output" }, host);
  [[out, "producers", 9], [withBat, "with batteries", 21]].forEach(([v, name, ly]) => {   // one label a line, a row each
    svgEl("line", { x1: x(v), x2: x(v), y1: ly + 2, y2: H, class: "ref" }, svg);
    svgEl("text", { x: x(v) - 3, y: ly, "text-anchor": "end", class: "axis" }, svg).textContent = `${name} ${v.toFixed(0)} MW`;
  });
  budget.forEach((b, i) => {
    const yy = top + i * rowH, w = Math.max(0.5, x(b.draw) - L), r = Math.min(4, w / 2), st = STATUS[b.state];
    svgEl("text", { x: L - 6, y: yy + 13, "text-anchor": "end", class: "axis" }, svg).textContent = b.name;
    svgEl("path", { d: `M${L},${yy + 4} H${L + w - r} Q${L + w},${yy + 4} ${L + w},${yy + 4 + r} V${yy + 15 - r} Q${L + w},${yy + 15} ${L + w - r},${yy + 15} H${L} Z`, fill: st[1] }, svg);
    const hit = svgEl("rect", { x: 0, y: yy, width: W, height: rowH, fill: "transparent" }, svg);
    hit.addEventListener("pointermove", e => tipShow(e, [[b.draw.toFixed(1) + " MW", b.name + " · " + b.what], [st[2], ""]]));
    hit.addEventListener("pointerleave", tipHide);
  });
}
const SVGNS = "http://www.w3.org/2000/svg";
let vizTip = null;
function tipShow(e, rows) {
  if (!vizTip) { vizTip = document.createElement("div"); vizTip.className = "viz-tip"; document.body.appendChild(vizTip); }
  vizTip.textContent = "";
  rows.forEach(([v, label], i) => {
    if (i) vizTip.appendChild(document.createElement("br"));
    vizTip.appendChild(Object.assign(document.createElement("b"), { textContent: v }));
    vizTip.appendChild(document.createTextNode(" " + label));
  });
  vizTip.hidden = false;
  vizTip.style.left = (e.clientX + 12) + "px";
  vizTip.style.top = (e.clientY + 12) + "px";
}
function tipHide() { if (vizTip) vizTip.hidden = true; }
function svgEl(tag, attrs, parent) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
}
function niceMax(v) {
  if (!(v > 0)) return 1;
  const p = Math.pow(10, Math.floor(Math.log10(v))), n = v / p;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 5 ? 5 : 10) * p;
}
// grouped vertical bars: groups (x categories) x series; values[g][s]; ref: a dashed reference line (a value)
function barChart(host, groups, series, colours, values, unit, ref, fmtV) {
  host.textContent = "";
  const W = 300, H = 150, L = 30, B = 18, T = 6;
  const max = niceMax(Math.max(ref || 0, ...values.flat().filter(Number.isFinite)) * 1.05);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": series.join(", ") + " by " + groups.join(", ") }, host);
  const y = v => H - B - (H - B - T) * Math.max(0, v) / max;
  for (let k = 0; k <= 4; k++) {
    const v = max * k / 4;
    svgEl("line", { x1: L, x2: W, y1: y(v), y2: y(v), class: "grid" }, svg);
    svgEl("text", { x: L - 4, y: y(v) + 3, "text-anchor": "end", class: "axis" }, svg).textContent = fmtV(v);
  }
  const gw = (W - L) / groups.length, inner = gw * 0.8, bw = Math.max(2, (inner - 2 * (series.length - 1)) / series.length);
  groups.forEach((gname, gi) => {
    const x0 = L + gi * gw + (gw - inner) / 2;
    series.forEach((sname, si) => {
      const v = values[gi][si];
      if (!Number.isFinite(v)) return;
      const x = x0 + si * (bw + 2), top = y(v), h = Math.max(0.5, H - B - top);
      const r = Math.min(4, bw / 2, h);
      const path = `M${x},${H - B} V${top + r} Q${x},${top} ${x + r},${top} H${x + bw - r} Q${x + bw},${top} ${x + bw},${top + r} V${H - B} Z`;
      svgEl("path", { d: path, fill: colours[si] }, svg);
      const hit = svgEl("rect", { x: x - 1, y: T, width: bw + 2, height: H - B - T, fill: "transparent" }, svg);
      hit.addEventListener("pointermove", e => tipShow(e, [[fmtV(v) + " " + unit, `${gname}, ${sname}`]]));
      hit.addEventListener("pointerleave", tipHide);
    });
    svgEl("text", { x: L + gi * gw + gw / 2, y: H - 5, "text-anchor": "middle", class: "axis" }, svg).textContent = gname;
  });
  if (ref) {
    svgEl("line", { x1: L, x2: W, y1: y(ref), y2: y(ref), class: "ref" }, svg);
    svgEl("text", { x: W, y: y(ref) - 3, "text-anchor": "end", class: "lab" }, svg).textContent = fmtV(ref) + " " + unit;
  }
  if (series.length > 1) {
    const lg = document.createElement("div");
    lg.className = "legend";
    series.forEach((s, i) => { const sp = document.createElement("span"); const sw = document.createElement("i"); sw.style.background = colours[i]; sp.append(sw, s); lg.appendChild(sp); });
    host.prepend(lg);
  }
}
// horizontal bars, one series: rows [label, value, note]
function hbarChart(host, rows, unit, colour) {
  host.textContent = "";
  const W = 300, rowH = 18, L = 104, H = rows.length * rowH + 4;
  const max = niceMax(Math.max(...rows.map(r => r[1])) * 1.05);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": rows.map(r => r[0]).join(", ") }, host);
  rows.forEach(([label, v, note], i) => {
    const yy = 2 + i * rowH, w = Math.max(0.5, (W - L - 44) * v / max);
    svgEl("text", { x: L - 6, y: yy + 12, "text-anchor": "end", class: "axis" }, svg).textContent = label;
    const r = Math.min(4, w / 2);
    svgEl("path", { d: `M${L},${yy + 3} H${L + w - r} Q${L + w},${yy + 3} ${L + w},${yy + 3 + r} V${yy + 13 - r} Q${L + w},${yy + 13} ${L + w - r},${yy + 13} H${L} Z`, fill: colour }, svg);
    svgEl("text", { x: L + w + 4, y: yy + 12, class: "lab" }, svg).textContent = (v >= 100 ? v.toFixed(0) : v.toFixed(1)) + " " + unit;
    const hit = svgEl("rect", { x: 0, y: yy, width: W, height: rowH, fill: "transparent" }, svg);
    hit.addEventListener("pointermove", e => tipShow(e, [[v.toFixed(2) + " " + unit, label + (note ? " · " + note : "")]]));
    hit.addEventListener("pointerleave", tipHide);
  });
}
function fillStats() {
  const s = shownAnalysis && shownAnalysis.report && shownAnalysis.report.stats;
  document.getElementById("stats-body").hidden = !s;
  document.getElementById("stats-status").textContent = s ? (s.unknown_blocks ? `${s.unknown_blocks} block(s) the game's definitions don't know aren't counted.` : "") : "Analyse a design to see its statistics.";
  if (!s) return;
  const t = (v, label) => { const d = document.createElement("div"); d.className = "tile"; d.append(Object.assign(document.createElement("b"), { textContent: v }), Object.assign(document.createElement("span"), { textContent: label })); return d; };
  const tiles = document.getElementById("stats-tiles");
  tiles.textContent = "";
  const p = s.power, tu = s.turning;
  tiles.append(t((s.mass / 1000).toFixed(0) + " t", "dry mass"), t((s.loads[2].mass / 1000).toFixed(0) + " t", "full at 1x (" + s.inventory_m3.toFixed(0) + " m³)"),
    t(p.sustained.toFixed(1) + " MW", "sustained power (" + p.with_batteries.toFixed(1) + " with batteries)"),
    (() => { const ev = p.budget.find(b => b.name === "everything") || { draw: p.max_total, state: "covered" };
      const tile = t(ev.draw.toFixed(1) + " MW", "everything at once (idle " + p.idle_total.toFixed(2) + ")");
      tile.querySelector("span").prepend(Object.assign(document.createElement("span"), { className: "st " + STATUS[ev.state][0], textContent: STATUS[ev.state][2] + " · " }));
      return tile; })());
  const env = document.getElementById("stats-env").value;
  const dirs = ["forward", "back", "up", "down", "left", "right"];
  barChart(document.getElementById("chart-accel"), dirs.map(d => d.replace("forward", "fwd")), s.accel.map(a => a.case), LOAD_BLUES,
    dirs.map(d => s.accel.map(a => a[env][d])), "m/s²", 0, v => v >= 10 ? v.toFixed(0) : v.toFixed(1));
  barChart(document.getElementById("chart-grav"), s.gravity.map(g => g.case.replace(" at ", " ")), ["with air", "airless"], PAIR,
    s.gravity.map(g => [g.air, g.airless]), "g", 1, v => v.toFixed(v >= 10 ? 0 : 2));
  budgetChart(document.getElementById("chart-budget"), p.budget, p.sustained, p.with_batteries);
  const bn = document.getElementById("budget-notes");
  bn.textContent = "";
  {
    const tb = document.createElement("table"), hd = tb.insertRow();
    for (const h of ["scenario", "draw", "", "batteries last", "alone"]) hd.appendChild(Object.assign(document.createElement("th"), { textContent: h }));
    hd.cells[3].title = "Starting full, with the producers making up what they can";
    hd.cells[4].title = "The batteries alone, no producers (if their output can carry the draw)";
    for (const b of p.budget) {
      const tr = tb.insertRow(), st = STATUS[b.state];
      tr.title = b.what;
      tr.insertCell().textContent = b.name;
      tr.insertCell().textContent = b.draw.toFixed(1) + " MW";
      const c = tr.insertCell();
      c.appendChild(Object.assign(document.createElement("span"), { className: "st " + st[0], textContent: st[2] }));
      if (b.state === "brown-out") c.appendChild(document.createTextNode(` ${b.short_mw.toFixed(1)} MW short`));
      tr.insertCell().textContent = b.state === "batteries" ? dur(b.batteries_last_s) : b.state === "covered" ? (b.recharge_mw ? `recharging ${b.recharge_mw.toFixed(1)} MW` : "-") : "-";
      tr.insertCell().textContent = dur(b.batteries_alone_s);
    }
    bn.appendChild(tb);
    bn.appendChild(Object.assign(document.createElement("p"), { className: "note", textContent:
      `Batteries: ${p.storage_mwh.toFixed(1)} MWh; give at most ${p.battery_out.toFixed(1)} MW, take at most ${p.battery_in.toFixed(1)} MW` +
      (p.recharge_efficiency ? ` (${Math.round(100 * p.recharge_efficiency)} % of it stored)` : "") +
      `. Producers ${p.sustained.toFixed(1)} MW, fuelled and in full sun. Three directions: ${p.three_directions.directions.join(" + ") || "-"} ` +
      `(${p.three_directions.draw.toFixed(1)} MW of thrusters; hydrogen thrusters burn fuel, not power).` }));
  }
  const jd = document.getElementById("stats-jump");
  jd.textContent = "";
  const j = s.jump;
  jd.appendChild(Object.assign(document.createElement("h3"), { className: "sub", textContent: j ? `Jump drives (${j.drives})` : "Jump drives" }));
  if (j) {
    const tb = document.createElement("table");
    const add = (k, v, title) => { const tr = tb.insertRow(); tr.insertCell().textContent = k; tr.insertCell().textContent = v; if (title) tr.title = title; };
    add("one drive charged", dur(j.one_charge_s), "On the power left after the idle draw (producers and batteries)");
    add("all charged", dur(j.all_charge_s), "The game shares the input equally, so they finish together; switching all but one off charges that one sooner");
    add("charging draw", j.charge_input_mw.toFixed(0) + " MW", `${j.spare_mw.toFixed(0)} MW to spare after the idle draw`);
    add("shortest jump", j.min_km.toFixed(0) + " km");
    for (const r of j.ranges) add("longest jump, " + r.case, r.km.toFixed(0) + " km", `Rated for ${j.rated_mass_t.toFixed(0)} t; past that the range shrinks with the mass`);
    jd.appendChild(tb);
  } else jd.appendChild(Object.assign(document.createElement("p"), { className: "note", textContent: "None." }));
  // fuel (hydrogen): a table a gas, its scenarios' rates and how long the tanks last
  const fd = document.getElementById("stats-fuel"), fu = s.fuel || { gases: {} };
  fd.textContent = "";
  const litres = v => v < 10000 ? `${v.toFixed(0)} L` : `${Math.round(v / 1000).toLocaleString()} kL`;
  if (fu.error) fd.append(Object.assign(document.createElement("h3"), { className: "sub", textContent: "Fuel" }),
    Object.assign(document.createElement("p"), { className: "note", textContent: "Not computed: " + fu.error }));
  for (const [gas, x] of Object.entries(fu.gases)) {
    fd.appendChild(Object.assign(document.createElement("h3"), { className: "sub",
      textContent: `${gas} (${x.tanks} tank${x.tanks === 1 ? "" : "s"}, ${litres(x.stored_l)})` }));
    const tb = document.createElement("table"), hd = tb.insertRow();
    for (const t of ["scenario", "burns", "tanks last", "with generators"]) hd.appendChild(Object.assign(document.createElement("th"), { textContent: t }));
    hd.cells[2].title = "Starting full";
    hd.cells[3].title = "Starting full, with the ice-to-gas generators making what they can (fed ice)";
    for (const r of x.scenarios) {
      const tr = tb.insertRow();
      tr.title = r.what;
      tr.insertCell().textContent = r.name;
      if (r.rate_ls === null) { const c = tr.insertCell(); c.colSpan = 3; c.textContent = r.what; continue; }
      tr.insertCell().textContent = litres(r.rate_ls) + "/s";
      tr.insertCell().textContent = dur(r.tanks_last_s);
      tr.insertCell().textContent = r.sustained ? "sustained" : x.generators_ls ? dur(r.with_generators_s) : "-";
    }
    fd.appendChild(tb);
    fd.appendChild(Object.assign(document.createElement("p"), { className: "note", textContent:
      `At full thrust: ${Object.entries(x.thrust_ls).filter(([, v]) => v).map(([d, v]) => `${d} ${litres(v)}/s`).join(", ") || "no fuelled thrusters"}. ` +
      (x.engines_ls ? `Engines at full output ${litres(x.engines_ls)}/s (${litres(x.engine_buffer_l)} in their own buffers). ` : "") +
      (x.generators_ls ? `Generators make ${litres(x.generators_ls)}/s from ice. ` : "") +
      "Rates are the game's (Space Engineers Offline's fuel facts)." }));
  }
  for (const [item, x] of Object.entries(fu.items || {})) {
    fd.append(Object.assign(document.createElement("h3"), { className: "sub", textContent: `${item.split("/").pop()} (${x.reactors} reactor${x.reactors === 1 ? "" : "s"})` }),
      Object.assign(document.createElement("p"), { className: "note", textContent:
        `${x.per_hour_kg.toFixed(0)} kg an hour at full output (${x.output_mw.toFixed(0)} MW); a reactor burns in proportion to its output. ` +
        `Their inventories take up to ${Math.round(x.held_kg).toLocaleString()} kg (${dur(x.held_s)} at full output).` }));
  }
  hbarChart(document.getElementById("chart-power"), [
    ...Object.entries(p.sources).map(([k, v]) => [k, v, "output"]), ["batteries (out)", p.with_batteries - p.sustained, `${p.storage_mwh.toFixed(1)} MWh stored`],
    ["idle draw", p.idle_total, Object.entries(p.idle).map(([k, v]) => `${k} ${v.toFixed(2)}`).join(", ")],
    ...Object.entries(p.max).sort((a, b) => b[1] - a[1]).map(([k, v]) => ["draw: " + k.replace(/ \(.*\)/, "").slice(0, 16), v, k])], "MW", "#5598e7");
  const more = document.getElementById("stats-more");
  more.textContent = "";
  const tbl = (head, rows) => {
    const tb = document.createElement("table");
    const tr0 = tb.insertRow(); for (const h of head) tr0.appendChild(Object.assign(document.createElement("th"), { textContent: h }));
    for (const r of rows) { const tr = tb.insertRow(); for (const c of r) tr.insertCell().textContent = c; }
    return tb;
  };
  const h = txt => Object.assign(document.createElement("h3"), { className: "sub", textContent: txt });
  const so = s.solar;
  if (so) {
    more.append(h(`Solar (${so.panels} panel${so.panels === 1 ? "" : "s"}, ${so.rated_mw.toFixed(2)} MW rated)`));
    more.append(tbl(["sun", "MW", "of rated"], [["at best", so.best_mw], ["on average (every direction)", so.average_mw], ["overhead", so.overhead_mw]]
      .map(([k, v]) => [k, v.toFixed(2), so.rated_mw ? Math.round(100 * v / so.rated_mw) + " %" : "-"])));
    more.append(Object.assign(document.createElement("p"), { className: "note", textContent:
      "The game's rule: each panel's facing against the sun, times the share of its 8 points with a clear line to the sun. " +
      "Shade here is from the panel's own grid only. The power budget counts the rated output (full sun on every panel)." }));
  }
  const sp = s.speed;
  if (sp) {
    more.append(h(`Top speed ${sp.max_m_s.toFixed(0)} m/s (the game's cap), in space`));
    more.append(tbl(["", ...sp.to_top.map(x => x.case)], [
      ["to top speed (forward)", ...sp.to_top.map(x => x.s ? `${dur(x.s)}, ${(x.m / 1000).toFixed(1)} km` : "-")],
      ["stop from it", ...sp.stop.map(x => x.s ? `${dur(x.s)}, ${(x.m / 1000).toFixed(1)} km` : "-")]]));
  }
  const wh = s.wheels;
  const offs = wh && wh.mounts ? Object.entries(wh.mounts).filter(([k]) => k !== "suspension") : [];
  if (offs.length)
    more.append(h("Wheels off suspensions"), Object.assign(document.createElement("p"), { className: "note", textContent:
      offs.map(([k, v]) => `${k} ${v}`).join(", ") + ". Fixed wheels are bumpers or skids; on rotors, driven wheels; on " +
      "hinges or pistons, legs or a suspension of their own (the physics bench drives suspension wheels only)." }));
  if (wh && wh.wheels) {
    const pc = a => a.map(v => Math.round(100 * v)).filter((v, i, x) => x.indexOf(v) === i).join("–") + " %";
    more.append(h(`Wheels (${wh.wheels}: ${Object.entries(wh.sizes).map(([k, v]) => `${k} ×${v}`).join(", ")})`));
    more.append(tbl(["", "as set", "at the maximum"], [
      ["speed cap", `${wh.speed.configured_m_s.toFixed(0)} m/s`, `${wh.speed.max_m_s.toFixed(0)} m/s`],
      ["power while driving", `${wh.power_mw.configured.toFixed(2)} MW`, `${wh.power_mw.max.toFixed(2)} MW`],
      ["drive push (a frame)", Math.round(wh.drive.configured).toLocaleString(), Math.round(wh.drive.max).toLocaleString()],
      ["power setting", pc(wh.settings.power), "100 %"], ["strength", pc(wh.settings.strength), "100 %"],
      ["friction", pc(wh.settings.friction), "100 %"]]));
    more.append(tbl(["axle (m along)", "wheels", "drive", "steer"], wh.axles.map(x => [x.station_m.toFixed(1), x.wheels, x.drive, x.steer])));
    more.append(Object.assign(document.createElement("p"), { className: "note", textContent:
      `${wh.driving} drive, ${wh.steering} steer (up to ${wh.max_steer_deg.toFixed(0)}°); wheelbase ${wh.wheelbase_m.toFixed(1)} m, track ${wh.track_m.toFixed(1)} m; ` +
      (wh.assist && (wh.assist.forward_n || wh.assist.down_n || wh.assist.lift_n) ?
        `Thrust in the wheels' frame: forward ${Math.round(wh.assist.forward_n / 1000)} kN (+${wh.assist.forward_m_s2.toFixed(1)} m/s²), ` +
        `down ${Math.round(wh.assist.down_n / 1000)} kN (+${Math.round(100 * wh.assist.down_share)} % weight on the tyres), ` +
        `lift ${Math.round(100 * wh.assist.lift_share)} % of its weight${wh.assist.can_fly ? " (it can fly)" : ""}. ` : "") +
      `idle ${wh.power_mw.idle.toFixed(3)} MW. The speed cap is the slowest driving wheel's limit (${(wh.speed.limit_m_s * 3.6).toFixed(0)} km/h) under the grid's top speed. ` +
      (wh.unknown && wh.unknown.length ? `Not computed: ${wh.unknown.join("; ")}.` : "") }));
    const bn = wh.bench;
    if (bn) {
      const row = (k, f) => [bn.set ? f(bn.set) : "-", bn.max ? f(bn.max) : "-"];
      const to = (x, v) => (x.accel && x.accel.t_to && x.accel.t_to[v] !== undefined) ? `${x.accel.t_to[v].toFixed(1)} s` : "-";
      const load = x => x.bottomed ? "bottoms out at its own mass" : x.load_kg ? `${Math.round(x.load_kg / 1000).toLocaleString()} t` : "over 1000× its mass";
      more.append(h("Wheels in the game's physics (flat ground, 1 g)"));
      more.append(tbl(["", "as set", "at the maximum"], [
        ["0 to 5 m/s", ...row(0, x => to(x, "5"))], ["0 to 10 m/s", ...row(0, x => to(x, "10"))],
        ["0 to 20 m/s", ...row(0, x => to(x, "20"))], ["0 to 50 m/s", ...row(0, x => to(x, "50"))],
        ["top speed reached", ...row(0, x => `${(x.accel.top_m_s || 0).toFixed(0)} m/s${x.accel.tipped ? " (tips over)" : ""}`)],
        ["springs carry", ...row(0, load)], ["sag at rest", ...row(0, x => `${Math.round(1000 * x.sag)} mm of ${x.travel.toFixed(2)} m`)]]));
      const as = bn.set && bn.set.assisted;
      if (as) more.append(tbl(["with the thrust assist at full", "as set"], [
        ["0 to 10 m/s", as.t_to && as.t_to["10"] !== undefined ? `${as.t_to["10"].toFixed(1)} s` : "-"],
        ["0 to 50 m/s", as.t_to && as.t_to["50"] !== undefined ? `${as.t_to["50"].toFixed(1)} s` : "-"],
        ["top speed reached", `${(as.top_m_s || 0).toFixed(0)} m/s${as.tipped ? " (tips over)" : ""}`]]));
      more.append(Object.assign(document.createElement("p"), { className: "note", textContent:
        "Space Engineers Offline's wheel bench: the game's own physics (Havok) and wheel constraint, the rover as built " +
        "(its chassis a box of its blocks' extents), driven as the game drives wheels, its gyros damping its turning. " +
        "The load is what its springs hold, its own mass included, before one bottoms out." +
        (wh.bench_skipped && wh.bench_skipped.length ? ` ${wh.bench_skipped.length} wheel(s) not upright were left out.` : "") }));
    }
  }
  more.append(h(`Turning (${tu.gyros} gyro${tu.gyros === 1 ? "" : "s"}${tu.max_deg_s ? `; at most ${tu.max_deg_s.toFixed(0)}°/s` : ""})`));
  if (Object.keys(tu.axes).length) {
    more.append(tbl(["axis", "°/s²", "90° turn"], Object.entries(tu.axes).map(([k, v]) => [k, v.deg_s2.toFixed(1), v.turn90_s ? v.turn90_s.toFixed(1) + " s" + (v.capped ? " (capped)" : "") : "-"])));
    more.append(Object.assign(document.createElement("p"), { className: "note", textContent:
      (tu.torque_used < tu.torque * 0.999 ? `The game cuts a light grid's gyro torque: ${Math.round(100 * tu.torque_used / tu.torque)} % here. ` : "") +
      "An estimate: the inertia is of point masses at the blocks' centres." }));
  } else more.append(Object.assign(document.createElement("p"), { className: "note", textContent: "No gyros." }));
  const c = s.combat;
  more.append(h("Armament and defences"));
  if (Object.keys(c.counts).length) {
    more.append(tbl(["kind", "count"], Object.entries(c.counts).map(([k, v]) => [k, v])));
    more.append(Object.assign(document.createElement("p"), { className: "note", textContent:
      (c.longest_range_m ? `Longest turret range ${c.longest_range_m.toFixed(0)} m. ` : "") + `Ammunition room ${(c.ammo_m3 * 1000).toFixed(0)} L. ` +
      "Blocks: " + Object.entries(c.by_type).map(([k, v]) => `${k.split("/")[1] || k} ×${v}`).join(", ") }));
    const dm = c.damage;
    if (dm && Object.keys(dm.weapons).length) {
      const n0 = v => Math.round(v).toLocaleString();
      more.append(h(`Damage to blocks a second: ${n0(dm.burst_dps)} in a burst, ${n0(dm.sustained_dps)} sustained`));
      more.append(tbl(["weapon", "×", "a shot", "burst", "sustained", "own ammo lasts"],
        Object.entries(dm.weapons).sort((a, b) => b[1].sustained_dps - a[1].sustained_dps).map(([k, v]) =>
          [k.split("/")[1] || k, v.count, n0(v.shot), n0(v.burst_dps), n0(v.sustained_dps), dur(v.fire_s)])));
      more.append(Object.assign(document.createElement("p"), { className: "note", textContent:
        "Nominal: every shot hits one block, the first ammo loaded. Sustained counts reloads and railguns' capacitors " +
        "recharging; a penetrator's damage is the pool it spends going through blocks. The game's figures (Space Engineers Offline)." }));
    }
  } else more.append(Object.assign(document.createElement("p"), { className: "note", textContent: "None." }));
  const all = document.getElementById("stats-table");
  all.textContent = "";
  all.append(tbl(["acceleration (m/s²)", ...s.accel.map(a => a.case)], dirs.flatMap(d => [["space " + d, ...s.accel.map(a => a.space[d].toFixed(2))], ["air " + d, ...s.accel.map(a => a.air[d].toFixed(2))]])),
    tbl(["gravity held (g)", ...s.gravity.map(g => g.case)], [["with air", ...s.gravity.map(g => g.air.toFixed(2))], ["airless", ...s.gravity.map(g => g.airless.toFixed(2))]]),
    tbl(["thrust (MN)", "space", "air", "by type"], dirs.map(d => [d, ((s.thrust_space[d] || 0) / 1e6).toFixed(2), ((s.thrust_air[d] || 0) / 1e6).toFixed(2),
      Object.entries(s.thrust[d]).map(([k, v]) => `${k} ${(v / 1e6).toFixed(1)}`).join(", ")])),
    tbl(["mass (t)", ...s.loads.map(l => l.case)], [["", ...s.loads.map(l => (l.mass / 1000).toFixed(0))]]));
}
document.getElementById("stats-env").addEventListener("change", fillStats);

// ---- the side panel's tabs: View (render, cutaway), Analysis, Generate. Which one is open is this viewer's own
// (kept in the browser, not shared)
const TAB_KEY = "se-generator.tab";
function showTab(name) {
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", String(b.dataset.tab === name));
  for (const t of document.querySelectorAll(".tab")) t.hidden = t.id !== "tab-" + name;
  store(TAB_KEY, name);
}
for (const b of document.querySelectorAll(".tabs button")) b.addEventListener("click", () => showTab(b.dataset.tab));
showTab(["view", "analysis", "stats", "generate"].includes(stored(TAB_KEY, "generate")) ? stored(TAB_KEY, "generate") : "generate");

// ---- the analysis's rooms and the plan's zones as lists: a room found by its number, the close calls at a glance
function analysisRooms() {
  const rep = shownAnalysis && shownAnalysis.report;
  if (!rep || !rep.layout || !rep.layout.rooms) return [];
  const said = new Map(), mine = new Set();
  for (const h of rep.hypotheses || []) if (h.kind === "room kind" && h.by !== "owner") said.set(h.subject, h);
  for (const c of rep.corrections || []) if (c.kind === "room kind") mine.add(c.subject);
  const plan = new Map(((rep.plan && rep.plan.rooms) || []).map(p => [p.index, p]));
  return rep.layout.rooms.map(r => ({ i: r.room, label: r.label, cells: r.cells, zones: r.zones, h: said.get(r.room), mine: mine.has(r.room),
    deck: plan.get(r.room)?.deck, decks: plan.get(r.room)?.decks }));
}
function roomColour(label) { return "#" + (ROOM_COLOURS[label] ?? 0xbbbbbb).toString(16).padStart(6, "0"); }
function fillRoomTable() {
  const body = document.querySelector("#room-table tbody"), rows = analysisRooms();
  const onlyClose = document.getElementById("room-close").checked, query = document.getElementById("room-pick").value;
  body.innerHTML = "";
  let close = 0, shown = 0;
  for (const r of rows) {
    const sure = r.h ? r.h.confidence : null;
    if (sure !== null && sure < 0.6) close++;
    if (onlyClose && !(sure !== null && sure < 0.6)) continue;
    if (!searchMatch(query, r.i, [r.label, ...Object.keys(r.zones || {}), ...(r.decks || []).map(d => "deck" + d)])) continue;
    if (placeFilter && !placeFilter.rooms.has(r.i)) continue;
    shown++;
    const tr = document.createElement("tr");
    tr.dataset.room = r.i;
    tr.className = (sure !== null && sure < 0.6 ? "close" : "") + (r.mine ? " mine" : "");
    const zones = r.zones ? Object.keys(r.zones).filter(z => z !== r.label) : [];
    const alt = r.h && r.h.alternatives.length ? r.h.alternatives[0].value : "";
    tr.innerHTML = `<td class="num"></td><td class="label"></td><td class="num"></td><td class="num"></td><td class="num sure"></td><td></td>`;
    tr.cells[0].textContent = r.i;
    tr.cells[1].textContent = r.label + (zones.length ? ` (+${zones.length})` : "");
    tr.cells[1].style.setProperty("--c", roomColour(r.label));
    tr.cells[1].title = r.zones ? "Uses in it: " + Object.entries(r.zones).map(([z, n]) => `${z} ${n}`).join(", ") : "One use";
    tr.cells[2].textContent = r.deck ?? "";
    tr.cells[2].title = r.decks && r.decks.length > 1 ? "spans decks " + r.decks.join(", ") : "";
    tr.cells[3].textContent = r.cells;
    tr.cells[4].textContent = sure === null ? "" : sure.toFixed(2);
    tr.cells[5].textContent = alt;
    tr.addEventListener("click", e => {
      const add = e.ctrlKey || e.metaKey || e.shiftKey;
      const now = selectedRooms();
      if (add) selectRooms(now.includes(r.i) ? now.filter(x => x !== r.i) : [...now, r.i]);
      else selectRooms(now.length === 1 && now[0] === r.i ? [] : [r.i]);
    });
    body.appendChild(tr);
  }
  document.getElementById("ana-rooms-sum").textContent = rows.length ? `${rows.length}, ${close} close call${close === 1 ? "" : "s"}` +
    (shown < rows.length ? `; ${shown} listed` : "") : "";
  roomTableMarks();
  resort(document.getElementById("room-table"));
}
document.getElementById("room-close").addEventListener("change", fillRoomTable);

// ---- sections and their levels (analyze/passes/sections.py): the general arrangement, fore to aft
let levelHL = null;
function outlineCells(cells) {
  if (levelHL) { scene.remove(levelHL); levelHL.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); levelHL = null; }
  if (!cells || !cells.length) { wakeRender(); return; }
  const S = overlay.userData.cell || 2.5;
  const geo = new THREE.BoxGeometry(S * 0.9, S * 0.12, S * 0.9);
  const mat = new THREE.MeshBasicMaterial({ color: 0x4dd2ff, transparent: true, opacity: 0.55, depthTest: false });
  const im = new THREE.InstancedMesh(geo, mat, cells.length);
  const m4 = new THREE.Matrix4();
  cells.forEach((c, i) => im.setMatrixAt(i, m4.makeTranslation(c[0] * S, c[1] * S - S * 0.44, c[2] * S)));   // a pad at each walked floor
  im.renderOrder = 7;
  levelHL = im;
  scene.add(im);
  wakeRender();
}
function fillSectionTable() {
  const body = document.querySelector("#section-table tbody"), rep = shownAnalysis && shownAnalysis.report;
  body.textContent = "";
  const secs = (rep && rep.plan && rep.plan.sections) || [];
  document.getElementById("ana-sections-sum").textContent = secs.length ? `${secs.length} section${secs.length === 1 ? "" : "s"}` : "";
  const row = (label, metres, cells, stations, at, indent, title, key) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td></td><td class="num"></td><td class="num"></td><td></td>`;
    tr.cells[0].textContent = label;
    tr.cells[0].style.paddingLeft = indent ? "16px" : "";
    tr.cells[0].style.fontWeight = indent ? "" : "600";
    tr.title = title || "";
    tr.cells[1].textContent = metres;
    tr.cells[2].textContent = cells;
    tr.cells[3].textContent = stations;
    tr.dataset.key = key;
    tr.addEventListener("click", () => choosePlace(key, label, at));
    body.appendChild(tr);
  };
  for (const s of secs) {
    const all = s.levels.flatMap(l => l.at || []);
    row(s.name, "", all.length, `${s.stations[1]} to ${s.stations[0]}`, all, false, `${s.id}: ${s.levels.length} level${s.levels.length === 1 ? "" : "s"}`, s.id);
    for (const l of [...s.levels].reverse()) row(l.name, l.metres, l.cells, "", l.at || [], true,
      (l.kind === "gallery" ? "A gallery: over a lower space of the section, not joined to it. " : "") +
      "What stands here: " + (Object.entries(l.roles || {}).map(([k, v]) => `${k} ${v}`).join(", ") || "nothing telling"),
      `${s.id}/${l.level}`);
  }
  resort(document.getElementById("section-table"));
}

// ---- decks: one chosen filters the rooms and zones lists to it and selects its zones in the view (with "Cut away
// everything outside the zones" on, only that deck shows)
// placeFilter: null, or {kind: "deck" | "place", key, name, rooms: Set of room indices, zone(planZone) -> bool,
// view(overlayZone) -> bool}: what the lists and the view's selection are narrowed to
let placeFilter = null, deckFilter = null;
function setPlace(f) {
  placeFilter = f;
  deckFilter = f && f.kind === "deck" ? f.key : null;
  fillDeckBar();
  for (const tr of document.querySelectorAll("#section-table tbody tr")) tr.classList.toggle("on", !!f && f.kind === "place" && tr.dataset.key === f.key);
  document.getElementById("place-note").textContent = f ? "showing " + f.name : "";
  fillRoomTable();
  fillZoneTable();
  zoneSel = f ? zoneMeshes.map(m => m.userData.zone).filter(z => f.view(z)).map(describe) : [];
  planOutline(null);
  applyZones();
}
function fillDeckBar() {
  const rep = shownAnalysis && shownAnalysis.report, decks = (rep && rep.plan && rep.plan.decks) || [];
  const bar = document.getElementById("deck-bar"), host = document.getElementById("deck-buttons");
  bar.hidden = !decks.length;
  host.textContent = "";
  if (deckFilter !== null && !decks.some(d => d.deck === deckFilter)) { deckFilter = null; placeFilter = null; }
  const btn = (label, value, title) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.title = title;
    b.setAttribute("aria-pressed", String(deckFilter === value));
    b.addEventListener("click", () => chooseDeck(deckFilter === value ? null : value));
    host.appendChild(b);
  };
  btn("all", null, "Every deck");
  for (const d of decks) btn(String(d.deck), d.deck, `Deck ${d.deck} at ${d.metres} m: ` +
    (Object.entries(d.kinds).map(([k, n]) => n > 1 ? `${k} ×${n}` : k).join(", ") || "no uses") + ` (${d.rooms.length} room${d.rooms.length === 1 ? "" : "s"})`);
}
function chooseDeck(n) {
  if (n === null) { setPlace(null); outlineCells(null); return; }
  const rep = shownAnalysis.report, rooms = new Set(((rep.plan && rep.plan.rooms) || []).filter(r => (r.decks || []).includes(n) || r.deck === n).map(r => r.index));
  outlineCells(null);
  setPlace({ kind: "deck", key: n, name: "deck " + n, rooms, zone: z => z.deck === n, view: z => z.deck === n });
}
// a section or a level: the rooms and zones whose cells meet the cells people stand on there
function choosePlace(key, name, at) {
  if (placeFilter && placeFilter.kind === "place" && placeFilter.key === key) { setPlace(null); outlineCells(null); placeCorrectUI(null); return; }
  placeCorrectUI(key, name, at);
  const S = overlay.userData.cell || 2.5;
  const keys = new Set(at.map(c => cellKey([c[0] * S, c[1] * S, c[2] * S])));
  const views = zoneMeshes.map(m => m.userData.zone).filter(z => { for (const k of z.keys) if (keys.has(k)) return true; return false; });
  const rooms = new Set(views.map(z => z.room).filter(r => r !== null && r !== undefined));
  const vset = new Set(views);
  outlineCells(at);
  setPlace({ kind: "place", key, name, rooms, zone: z => z.rooms.some(r => rooms.has(+r.replace("room ", ""))), view: z => vset.has(z) });
}
// the owner's corrections beyond a room's kind (corrections.py): a section's or level's name and role, a room's sign,
// rooms that are one, an area inside a room; each posted, then the analysis runs again with it
async function postCorrection(body, note) {
  if (!currentSrc) return;
  note.textContent = body.value === null ? "taking it back ..." : "correcting ...";
  try {
    const r = await (await fetch("/api/corrections", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.assign({ src: currentSrc }, body)) })).json();
    if (r.error) { note.textContent = r.error; return; }
    analysisCache.delete(viewKey || currentSrc);
    await analyse(true);
  } catch (e) { note.textContent = "failed: " + e.message; }
}
function ownerRow(kind, at) {
  const rep = shownAnalysis && shownAnalysis.report;
  return ((rep && rep.corrections) || []).find(c => c.kind === kind && JSON.stringify(c.at) === JSON.stringify(at));
}
function placeCorrectUI(key, name, at) {
  const row = document.getElementById("place-correct");
  row.hidden = !key || !at || !at.length;
  if (row.hidden) return;
  const level = key.includes("/");
  const rep = shownAnalysis && shownAnalysis.report;
  const sec = ((rep && rep.plan && rep.plan.sections) || []).find(s => s.id === key.split("/")[0]);
  const lv = level && sec ? sec.levels.find(l => `${sec.id}/${l.level}` === key) : null;
  const cell = (lv ? lv.at : sec ? sec.levels.flatMap(l => l.at || []) : at)[0];
  row.dataset.kind = level ? "level" : "section";
  row.dataset.at = JSON.stringify(cell);
  document.getElementById("pc-what").textContent = level ? "level" : "section";
  document.getElementById("pc-name").value = name;
  document.getElementById("pc-role").hidden = level;
  document.getElementById("pc-role").value = "";
  const was = (lv || sec || {}).was;
  const mine = ownerRow(row.dataset.kind, cell) || (sec && sec.levels.flatMap(l => l.at || []).some(c => ownerRow(row.dataset.kind, c)));
  document.getElementById("pc-clear").hidden = !(lv || sec || {}).corrected;
  document.getElementById("pc-note").textContent = was ? `the analysis: ${was.name || ""}${was.role ? " (" + was.role + ")" : ""}` : "";
  void mine;
}
function placeCorrect(take) {
  const row = document.getElementById("place-correct");
  const value = take ? null : Object.assign({ name: document.getElementById("pc-name").value.trim() },
    row.dataset.kind === "section" && document.getElementById("pc-role").value ? { role: document.getElementById("pc-role").value } : {});
  let at = JSON.parse(row.dataset.at);
  if (take) {                                             // the correction's own cell (any cell of the section or level)
    const c = ((shownAnalysis && shownAnalysis.report && shownAnalysis.report.corrections) || []).find(x => x.kind === row.dataset.kind);
    const rep = shownAnalysis.report, key = placeFilter && placeFilter.key;
    const sec = (rep.plan.sections || []).find(s => key && s.id === key.split("/")[0]);
    const cells = new Set((sec ? sec.levels.flatMap(l => l.at || []) : []).map(x => JSON.stringify(x)));
    const mine = (rep.corrections || []).find(x => x.kind === row.dataset.kind && cells.has(JSON.stringify(x.at)));
    if (mine) at = mine.at; else if (c) at = c.at;
  }
  postCorrection({ kind: row.dataset.kind, at, value }, document.getElementById("pc-note"));
}
function roomExtraUI() {                                  // the sign of one room; joining two or more
  const rooms = selectedRooms(), rep = shownAnalysis && shownAnalysis.report;
  const join = document.getElementById("room-join");
  const joins = ((rep && rep.corrections) || []).filter(c => c.kind === "rooms join");
  join.hidden = rooms.length < 2 && !joins.length;
  document.getElementById("rj-what").textContent = rooms.length >= 2 ? `Rooms ${rooms.join(", ")}:` : "";
  document.getElementById("rj-apply").hidden = rooms.length < 2;
  const undo = document.getElementById("rj-undo");
  undo.textContent = "";
  for (const c of joins) {
    const b = document.createElement("button");
    b.textContent = "undo a join";
    b.title = `Your join of the rooms at ${c.at} and ${c.value}: take it back`;
    b.addEventListener("click", () => postCorrection({ kind: "rooms join", at: c.at, value: null }, document.getElementById("rj-note")));
    undo.appendChild(b);
  }
  if (rooms.length === 1 && rep && rep.layout && rep.layout.rooms[rooms[0]]) {
    document.getElementById("rc-sign").value = rep.layout.rooms[rooms[0]].signage || "";
  }
}
function areaCorrectUI(z) {
  const row = document.getElementById("area-correct");
  row.hidden = !z || !z.cell || z.type !== "use";
  if (row.hidden) return;
  row.dataset.at = JSON.stringify(z.cell);
  document.getElementById("ac-what").textContent = z.id;
  const sel = document.getElementById("ac-label");
  if (!sel.options.length) {
    for (const k of Object.keys(ROOM_COLOURS).sort()) sel.appendChild(Object.assign(document.createElement("option"), { value: k, textContent: k }));
  }
  if ([...sel.options].some(o => o.value === z.kind)) sel.value = z.kind;
  document.getElementById("ac-clear").hidden = !z.was;
  document.getElementById("ac-note").textContent = z.was ? `the analysis: ${z.was}` : "";
}
function selectedRooms() {
  return zoneSel.length ? [...new Set(selectedHere().map(z => z.room).filter(r => r !== null && r !== undefined))] : [];
}
function selectRooms(list) {                   // the zones of these rooms selected (nothing else)
  const want = new Set(list.map(Number));
  zoneSel = zoneMeshes.map(m => m.userData.zone).filter(z => want.has(z.room)).map(describe);
  planOutline(null);
  applyZones();
  const missing = [...want].filter(i => !zoneMeshes.some(m => m.userData.zone.room === i));
  document.getElementById("rc-note").textContent = missing.length ? `no room ${missing.join(", ")} in this analysis` : document.getElementById("rc-note").textContent;
}
// A search: comma-separated groups, each of words that must all match. A word matches a number containing it, a
// range "5-7" covering the number, or any text given (a label, zone names) containing it, case aside.
function searchMatch(query, number, texts) {
  const hay = texts.join(" ").toLowerCase(), n = number === null || number === undefined ? null : String(number);
  const groups = query.toLowerCase().split(",").map(g => g.split(/\s+/).filter(Boolean)).filter(g => g.length);
  if (!groups.length) return true;
  return groups.some(words => words.every(w => {
    const m = /^(\d+)-(\d+)$/.exec(w);
    if (m && n !== null) return +n >= Math.min(+m[1], +m[2]) && +n <= Math.max(+m[1], +m[2]);
    if (/^\d+$/.test(w) && n !== null && n.includes(w)) return true;
    return hay.includes(w);
  }));
}
function parseRooms(text) {                    // "3, 5-7" -> [3, 5, 6, 7]
  const out = [];
  for (const part of text.split(/[,\s]+/).filter(Boolean)) {
    const m = /^(\d+)(?:-(\d+))?$/.exec(part);
    if (!m) continue;
    const a = +m[1], b = m[2] === undefined ? a : +m[2];
    for (let i = Math.min(a, b); i <= Math.max(a, b) && out.length < 500; i++) out.push(i);
  }
  return out;
}
{
  const pick = document.getElementById("room-pick");
  const listed = () => [...document.querySelectorAll("#room-table tbody tr")].map(tr => +tr.dataset.room);
  const go = add => selectRooms(add ? [...new Set([...selectedRooms(), ...listed()])] : listed());
  pick.addEventListener("input", fillRoomTable);
  pick.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); go(e.shiftKey); } });
  document.getElementById("room-pick-go").addEventListener("click", () => go(false));
  document.getElementById("room-pick-clear").addEventListener("click", () => { pick.value = ""; fillRoomTable(); selectRooms([]); });
  const zpick = document.getElementById("zone-pick");
  const zgo = () => {
    const rep = shownAnalysis && shownAnalysis.report, ids = new Set([...document.querySelectorAll("#zone-table tbody tr")].map(tr => tr.dataset.zone));
    const zs = ((rep && rep.plan && rep.plan.zones) || []).filter(z => ids.has(z.id));
    selectRooms([...new Set(zs.flatMap(z => z.rooms.map(r => +r.replace("room ", ""))))]);
    planOutline(zs.length ? zs : null);
  };
  zpick.addEventListener("input", fillZoneTable);
  zpick.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); zgo(); } });
  document.getElementById("zone-pick-go").addEventListener("click", zgo);
  document.getElementById("zone-pick-clear").addEventListener("click", () => { zpick.value = ""; fillZoneTable(); planOutline(null); selectRooms([]); });
}
function roomTableMarks() {
  const on = new Set(selectedRooms());
  for (const tr of document.querySelectorAll("#room-table tbody tr")) tr.classList.toggle("on", on.has(+tr.dataset.room));
  // one room: what the analysis read in it, and the plan's zones it's part of
  const box = document.getElementById("room-detail"), rooms = [...on];
  const rep = shownAnalysis && shownAnalysis.report;
  box.hidden = rooms.length !== 1 || !rep;
  if (box.hidden) { if (!compZone) document.getElementById("comp-pop").hidden = true; return; }
  const i = rooms[0], r = analysisRooms().find(x => x.i === i);
  if (!r) { box.hidden = true; return; }
  box.innerHTML = "";
  const head = document.createElement("div");
  head.innerHTML = "<b></b> <span class='note'></span>";
  head.querySelector("b").textContent = `Room ${i}: ${r.label}`;
  head.querySelector(".note").textContent = r.h ? `sure ${r.h.confidence.toFixed(2)}` +
    (r.h.alternatives.length ? "; or " + r.h.alternatives.map(a => `${a.value} ${a.confidence.toFixed(2)}`).join(", ") : "") : "";
  box.appendChild(head);
  const ul = document.createElement("ul");
  for (const e of (r.h ? r.h.evidence : [])) ul.appendChild(Object.assign(document.createElement("li"), { textContent: e }));
  if (r.zones) ul.appendChild(Object.assign(document.createElement("li"), { textContent: "uses in it: " + Object.entries(r.zones).map(([z, n]) => `${z} ${n} cells`).join(", ") }));
  const pr = rep.plan && rep.plan.rooms.find(x => x.index === i);
  if (pr) {
    const n = {};
    for (const b of pr.blocks) { const k = b[2].split("/")[1] || b[2].split("/")[0]; n[k] = (n[k] || 0) + 1; }
    ul.appendChild(Object.assign(document.createElement("li"), { textContent: `its blocks (${pr.blocks.length}): ` +
      Object.entries(n).sort((a, b) => b[1] - a[1]).slice(0, 12).map(([k, c]) => c > 1 ? `${k} ×${c}` : k).join(", ") }));
  }
  if (pr && pr.deck !== undefined && pr.deck !== null) {
    ul.appendChild(Object.assign(document.createElement("li"), { textContent: `deck ${pr.deck}` +
      (pr.decks.length > 1 ? ` (spans ${pr.decks.join(", ")})` : "") + `; ${pr.height} cell${pr.height === 1 ? "" : "s"} tall` }));
    if (pr.neighbours.length) ul.appendChild(Object.assign(document.createElement("li"), { textContent: "opens into: " +
      pr.neighbours.map(n => `${n.to} (${n.by})`).join(", ") }));
  }
  if (pr) showComposition(`Room ${i}: ${r.label}${pr.signage ? ` (${pr.signage})` : ""}`, (pr.deck ? `deck ${pr.deck} · ` : "") + `${r.cells} cells` +
    ((pr.shares_air || []).length ? ` · shares its air (compartment ${pr.compartment}) with room ${pr.shares_air.join(", ")}` : ""),
    [["In the room", pr.blocks], ["Working blocks in its walls", pr.walls || []]], pr.structure);
  const zs = rep.plan ? rep.plan.zones.filter(z => z.level === "zone" && z.rooms.includes("room " + i)).map(z => z.id) : [];
  if (zs.length) ul.appendChild(Object.assign(document.createElement("li"), { textContent: "in the plan's uses and systems: " + zs.join(", ") }));
  box.appendChild(ul);
}

// ---- the block composition pop-up over the view: what a selected room (or a zone from the plan's list) is made
// of, block type by block type, with the game's names for them (the build menu's catalogue)
let compZone = null, blockNames = null;
async function blockLabels() {
  if (blockNames) return blockNames;
  blockNames = {};
  for (const size of ["Large", "Small"]) {
    try { for (const b of await (await fetch("/api/catalogue?size=" + size)).json()) if (b.label) blockNames[b.key] = b.label; } catch (e) { /* subtype names */ }
  }
  return blockNames;
}
function showComposition(title, note, sections, structure) {
  const pop = document.getElementById("comp-pop");
  document.getElementById("comp-title").textContent = title;
  document.getElementById("comp-note").textContent = note;
  const body = document.getElementById("comp-body");
  const draw = names => {
    body.textContent = "";
    for (const [head, blocks] of sections) {
      if (!blocks || !blocks.length) continue;
      const n = new Map();
      for (const b of blocks) {
        const k = b[2], e = n.get(k) || { key: k, family: b[3] || "", count: 0 };
        e.count++;
        n.set(k, e);
      }
      body.appendChild(Object.assign(document.createElement("h4"), { textContent: `${head} (${blocks.length})` }));
      const tb = document.createElement("table");
      tb.className = "sortable";
      const hr = tb.insertRow();
      for (const [h, cls] of [["Block", ""], ["Family", ""], ["Count", "num"]]) hr.appendChild(Object.assign(document.createElement("th"), { textContent: h, className: cls }));
      for (const e of [...n.values()].sort((a, b) => b.count - a.count || a.family.localeCompare(b.family))) {
        const tr = tb.insertRow();
        tr.insertCell().textContent = names[e.key] || e.key.split("/")[1] || e.key;
        tr.cells[0].title = e.key;
        tr.insertCell().textContent = e.family;
        const c = tr.insertCell();
        c.className = "num";
        c.textContent = e.count;
      }
      body.appendChild(tb);
    }
    if (structure && Object.keys(structure).length) {
      body.appendChild(Object.assign(document.createElement("h4"), { textContent: "Its structure (in it and its walls)" }));
      body.appendChild(Object.assign(document.createElement("div"), { textContent: Object.entries(structure).map(([k, v]) => `${k} ${v}`).join(", ") }));
    }
    if (!body.childNodes.length) body.appendChild(Object.assign(document.createElement("p"), { className: "note", textContent: "No blocks but its structure." }));
  };
  draw(blockNames || {});
  pop.hidden = false;
  if (!blockNames) blockLabels().then(names => { if (!pop.hidden && document.getElementById("comp-title").textContent === title) draw(names); });
}
document.getElementById("comp-close").addEventListener("click", () => { document.getElementById("comp-pop").hidden = true; compZone = null; });

// the plan's zones and groups: one selected outlines its blocks (wherever they stand) and selects its rooms
let planHL = null;
function planOutline(z) {
  if (planHL) { scene.remove(planHL); planHL.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); planHL = null; }
  const zs = !z ? [] : Array.isArray(z) ? z : [z];
  const on = new Set(zs.map(x => x.id));
  compZone = zs.length ? zs : null;
  if (zs.length && zs.every(x => x.kind === "circulation")) {
    const rep0 = shownAnalysis.report, ids0 = new Set(zs.flatMap(x => [x.id, ...(x.members || [])]));
    const parts = rep0.plan.zones.filter(x => ids0.has(x.id) && x.level === "zone");
    const by = {};
    for (const p of parts) by[p.tag] = (by[p.tag] || 0) + p.cells;
    showComposition(zs.length === 1 ? zs[0].id : `${zs.length} areas`, "circulation: where people walk", [], null);
    document.getElementById("comp-body").textContent = Object.entries(by).map(([k, v]) => `${k}: ${v} cells`).join(" · ") +
      (parts.length ? ` · rooms ${[...new Set(parts.flatMap(p => p.rooms.map(r => r.replace("room ", ""))))].join(", ") || "none (outside rooms)"}` : "");
  } else if (zs.length) {
    const rep0 = shownAnalysis.report, ids0 = new Set(zs.flatMap(x => [x.id, ...(x.members || [])]));
    const bl = rep0.plan.zones.filter(x => ids0.has(x.id)).flatMap(x => x.blocks);
    showComposition(zs.length === 1 ? zs[0].id : `${zs.length} areas`, zs.length === 1 ? (zs[0].why || "") : zs.map(x => x.id).join(", "),
      [["Its blocks, wherever they stand", bl]], null);
  } else if (document.getElementById("room-detail").hidden) document.getElementById("comp-pop").hidden = true;
  for (const tr of document.querySelectorAll("#zone-table tbody tr")) tr.classList.toggle("on", on.has(tr.dataset.zone));
  if (!zs.length) return;
  const rep = shownAnalysis.report, S = overlay.userData.cell || 2.5;
  const ids = new Set(zs.flatMap(x => [x.id, ...(x.members || [])]));
  const walked = rep.plan.zones.filter(x => ids.has(x.id) && x.at).flatMap(x => x.at);
  outlineCells(walked.length ? walked : null);                   // circulation: where people walk
  const blocks = rep.plan.zones.filter(x => ids.has(x.id)).flatMap(x => x.blocks).filter(b => b[0] === 0);
  const geo = new THREE.BoxGeometry(S * 1.04, S * 1.04, S * 1.04), edges = new THREE.EdgesGeometry(geo);
  planHL = new THREE.Group();
  const mat = new THREE.LineBasicMaterial({ color: 0xffd34d, depthTest: false });
  const seen = new Set();
  for (const b of blocks) {
    const k = b[1].join(",");
    if (seen.has(k)) continue;
    seen.add(k);
    const l = new THREE.LineSegments(edges, mat);
    l.position.set(b[1][0] * S, b[1][1] * S, b[1][2] * S);
    l.renderOrder = 6;
    planHL.add(l);
  }
  scene.add(planHL);
  wakeRender();
}
function fillZoneTable() {
  const body = document.querySelector("#zone-table tbody"), rep = shownAnalysis && shownAnalysis.report;
  body.innerHTML = "";
  const zones = (rep && rep.plan && rep.plan.zones) || [];
  const groups = zones.filter(z => z.level === "group"), loose = zones.filter(z => z.level === "zone" && !z.parent);
  const query = document.getElementById("zone-pick").value;
  const hit = z => searchMatch(query, null, [z.id, z.kind, z.type || "", z.why || "", ...z.rooms.map(r => r.replace("room ", "#"))]) ||
    z.rooms.some(r => searchMatch(query, +r.replace("room ", ""), [z.id, z.kind, z.why || ""]));
  let shown = 0;
  const row = (z, indent) => {
    if (!hit(z)) return;
    if (placeFilter && z.level === "zone" && !placeFilter.zone(z)) return;
    if (placeFilter && z.level === "group" && !(z.members || []).some(id => { const m = zones.find(x => x.id === id); return m && placeFilter.zone(m); })) return;
    shown++;
    const tr = document.createElement("tr");
    tr.dataset.zone = z.id;
    tr.innerHTML = `<td class="label"></td><td></td><td class="num"></td><td class="num"></td><td class="num"></td><td></td>`;
    tr.cells[0].textContent = (indent ? "  " : "") + z.id;
    tr.cells[0].style.paddingLeft = indent ? "16px" : "";
    tr.cells[0].style.setProperty("--c", roomColour(z.kind));
    tr.cells[0].title = z.why || "";
    tr.cells[1].textContent = z.type || (z.level === "group" ? "group" : "");
    tr.cells[2].textContent = z.deck ?? "";
    tr.cells[3].textContent = z.block_count;
    tr.cells[4].textContent = z.cells || "";
    if (z.circulation_cells && z.type !== "circulation") tr.cells[4].title = `${z.circulation_cells} walked cells of it are circulation (a way through it), not its own floor`;
    tr.cells[5].textContent = z.rooms.map(r => r.replace("room ", "")).join(", ");
    tr.addEventListener("click", () => {
      const already = tr.classList.contains("on");
      selectRooms(already ? [] : z.rooms.map(r => +r.replace("room ", "")));
      planOutline(already ? null : z);
      areaCorrectUI(already ? null : z);
      if (already) outlineCells(null);
    });
    body.appendChild(tr);
  };
  for (const g of groups) { row(g, false); for (const id of g.members || []) { const z = zones.find(x => x.id === id); if (z) row(z, true); } }
  for (const z of loose) row(z, false);
  const nType = t => zones.filter(z => z.level === "zone" && z.type === t).length;
  document.getElementById("ana-zones-sum").textContent = zones.length ? [[nType("use"), "use"], [nType("system"), "system"], [nType("circulation"), "circulation"], [nType("bank"), "bank"], [groups.length, "group"]].map(([n, w]) => `${n} ${w}${n === 1 || w === "circulation" ? "" : "s"}`).join(", ") +
    (query.trim() || placeFilter ? `; ${shown} listed` : "") : "";
  resort(document.getElementById("zone-table"));
}

// ---- corrections (corrections.py): with the zones of one air room selected, the owner can say what the room is.
// The analysis runs again with it; the room keeps the label everywhere, and what the analysis had said is kept
// beside the correction (the "to review" list shows the pair).
function roomCorrectUI() {
  roomExtraUI();
  const row = document.getElementById("room-correct");
  const rooms = zoneSel.length ? [...new Set(selectedHere().map(z => z.room).filter(r => r !== null && r !== undefined))] : [];
  row.hidden = rooms.length !== 1;
  if (row.hidden) return;
  const room = rooms[0], sel = document.getElementById("rc-label");
  row.dataset.room = room;
  document.getElementById("rc-room").textContent = room;
  if (!sel.options.length) {
    for (const k of Object.keys(ROOM_COLOURS).sort()) sel.appendChild(Object.assign(document.createElement("option"), { value: k, textContent: k }));
  }
  const rep = shownAnalysis && shownAnalysis.report;
  const mine = ((rep && rep.corrections) || []).find(c => c.kind === "room kind" && c.subject === room);
  const now = rep && rep.layout && rep.layout.rooms && rep.layout.rooms[room] ? rep.layout.rooms[room].label : null;
  if (now && [...sel.options].some(o => o.value === now)) sel.value = now;
  const said = ((rep && rep.hypotheses) || []).find(h => h.kind === "room kind" && h.subject === room && h.by !== "owner");
  document.getElementById("rc-clear").hidden = !mine;
  document.getElementById("rc-note").textContent = (mine ? "yours: " + mine.value + "; " : "") +
    (said ? `the analysis: ${said.value} (${said.confidence.toFixed(2)}` + (said.alternatives.length ? `, or ${said.alternatives[0].value}` : "") + ")" : "");
}
async function roomCorrect(value) {
  const row = document.getElementById("room-correct"), note = document.getElementById("rc-note");
  if (!currentSrc || row.hidden) return;
  note.textContent = value === null ? "taking it back ..." : "correcting ...";
  try {
    const r = await (await fetch("/api/corrections", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ src: currentSrc, kind: "room kind", room: +row.dataset.room, value }) })).json();
    if (r.error) { note.textContent = r.error; return; }
    analysisCache.delete(viewKey || currentSrc);
    await analyse(true);                                   // the analysis again, with the correction
  } catch (e) { note.textContent = "failed: " + e.message; }
}
document.getElementById("rc-apply").addEventListener("click", () => roomCorrect(document.getElementById("rc-label").value));
// tuning from the corrections (tuning.py): a preview, then the owner applies a row
async function tuneCall(body) {
  const r = await (await fetch("/api/tuning", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })).json();
  if (r.error) throw new Error(r.error);
  return r;
}
async function tuneShow() {
  const g = await (await fetch("/api/tuning")).json();
  const n = Object.keys(g.tuned || {}).length;
  document.getElementById("tune-sum").textContent = n ? `${n} tuned` : "";
}
document.getElementById("tune-preview").addEventListener("click", async () => {
  const note = document.getElementById("tune-note"), body = document.querySelector("#tune-table tbody");
  note.textContent = "trying the thresholds' other values ...";
  body.textContent = "";
  try {
    const p = await tuneCall({ action: "preview" });
    note.textContent = `${p.corrections} correction${p.corrections === 1 ? "" : "s"} in ${p.sources.length} design${p.sources.length === 1 ? "" : "s"}; the analysis agrees with ${p.agree}` +
      (p.rows.length ? "" : ": no threshold's other values change that, nothing to tune") + ` (${p.seconds} s)`;
    for (const r of p.rows) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td></td><td class="num"></td><td class="num"></td><td class="num"></td><td class="num"></td><td><button>Apply</button></td>`;
      tr.cells[0].textContent = r.knob; tr.cells[0].title = r.label;
      tr.cells[1].textContent = +(+r.now).toFixed(3); tr.cells[2].textContent = +(+r.value).toFixed(3);
      tr.cells[3].textContent = `${r.agree} (${r.gain > 0 ? "+" : ""}${r.gain})`;
      tr.cells[4].textContent = r.flips === null ? "" : r.flips; tr.cells[4].title = (r.examples || []).join("\n");
      tr.querySelector("button").addEventListener("click", async () => {
        await tuneCall({ action: "apply", knob: r.knob, value: r.value });
        note.textContent = `${r.knob} = ${r.value}: analysing again ...`;
        analysisCache.clear();
        await tuneShow();
        await analyse(true);
      });
      body.appendChild(tr);
    }
  } catch (e) { note.textContent = "failed: " + e.message; }
});
document.getElementById("tune-reset").addEventListener("click", async () => {
  await tuneCall({ action: "reset" });
  document.getElementById("tune-note").textContent = "tuned values dropped: analysing again ...";
  analysisCache.clear();
  await tuneShow();
  await analyse(true);
});
tuneShow();
document.getElementById("pc-apply").addEventListener("click", () => placeCorrect(false));
document.getElementById("pc-clear").addEventListener("click", () => placeCorrect(true));
document.getElementById("rc-sign").addEventListener("change", ev => {
  const row = document.getElementById("room-correct");
  if (!row.hidden) postCorrection({ kind: "signage", room: +row.dataset.room, value: ev.target.value || null }, document.getElementById("rc-note"));
});
document.getElementById("rj-apply").addEventListener("click", async () => {
  const rooms = selectedRooms(), note = document.getElementById("rj-note");
  for (const other of rooms.slice(1).reverse()) {           // the highest first: earlier numbers don't move
    await fetch("/api/corrections", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ src: currentSrc, kind: "rooms join", room: rooms[0], other }) });
  }
  note.textContent = "joined: analysing again ...";
  analysisCache.delete(viewKey || currentSrc);
  await analyse(true);
});
document.getElementById("ac-apply").addEventListener("click", () => {
  const row = document.getElementById("area-correct");
  postCorrection({ kind: "area", at: JSON.parse(row.dataset.at), value: document.getElementById("ac-label").value }, document.getElementById("ac-note"));
});
document.getElementById("ac-clear").addEventListener("click", () => {
  const row = document.getElementById("area-correct");
  postCorrection({ kind: "area", at: JSON.parse(row.dataset.at), value: null }, document.getElementById("ac-note"));
});
document.getElementById("rc-clear").addEventListener("click", () => roomCorrect(null));

function describe(z) { return { label: z.label, keys: z.keys }; }

function toggleZone(z) {
  const i = zoneSel.findIndex(d => zoneMatch(z, d));
  if (i >= 0) zoneSel.splice(i, 1); else zoneSel.push(describe(z));
  applyZones();
}

function toggleLabel(label) {
  const zs = zoneMeshes.map(m => m.userData.zone).filter(z => z.label === label);
  const on = zs.filter(z => zoneSel.some(d => zoneMatch(z, d)));
  if (on.length) zoneSel = zoneSel.filter(d => !on.some(z => zoneMatch(z, d)));
  else zoneSel.push(...zs.map(describe));
  applyZones();
}

// The zone cutaway: every block outside the zones (the selection, else all of them) hidden; blocks in a zone or
// touching it stay, so a room keeps its walls, floor and what's in it.
function applyZoneCut() {
  const on = document.getElementById("zone-cut").checked && zoneMeshes.length > 0;
  let keep = null;
  if (on) {
    keep = new Set();
    const S = overlay.userData.cell;
    for (const z of selectedHere()) {
      for (const c of z.cells) {
        keep.add(cellKey(c));
        for (const [dx, dy, dz] of [[S, 0, 0], [-S, 0, 0], [0, S, 0], [0, -S, 0], [0, 0, S], [0, 0, -S]]) {
          keep.add(cellKey([c[0] + dx, c[1] + dy, c[2] + dz]));
        }
      }
    }
  }
  const m4 = new THREE.Matrix4(), off = new THREE.Vector3(), p = new THREE.Vector3(), zero = new THREE.Matrix4().makeScale(0, 0, 0);
  for (const im of design.children) {
    if (!im.isInstancedMesh || im.userData.faded) continue;
    const orig = im.userData.orig, info = im.userData.info;
    if (!orig || !info) continue;
    for (let i = 0; i < im.count; i++) {
      m4.fromArray(orig, i * 16);
      let show = true;
      if (keep) {
        show = false;
        const S = info.cell, n = info.size;
        for (let x = 0; x < n[0] && !show; x++) for (let y = 0; y < n[1] && !show; y++) for (let z = 0; z < n[2] && !show; z++) {
          off.set((x - (n[0] - 1) / 2) * S, (y - (n[1] - 1) / 2) * S, (z - (n[2] - 1) / 2) * S);
          p.copy(off).applyMatrix4(m4);
          if (keep.has(cellKey([p.x, p.y, p.z]))) show = true;
        }
      }
      im.setMatrixAt(i, show ? m4 : zero);
    }
    im.instanceMatrix.needsUpdate = true;
  }
}

let zonePreset = true;                    // &zones=bridge,engineering and &zonecut, once (a link that shows a view)
// The cutaway's planes on the design's mirror planes (the analysis's mirroring pass: per axis, the plane the hull's
// skin mirrors best across). move: "unplaced" (a new analysis: only the planes the user hasn't placed go there),
// "all" (the button) or "none" (only the button and its note are set). A mirror plane through the middle of a row
// of blocks is kept exactly (the cut halves that row): it's the plane itself that's wanted, not the nearest face.
function mirrorPlanes(a, move) {
  // one an axis: the owner's correction when there is one, else the pass's own
  const all = ((a && a.report && a.report.hypotheses) || []).filter(h => h.kind === "mirror" && h.value && h.value.view);
  const hs = all.filter(h => h.by === "owner" || !("corrected" in h));
  const btn = document.getElementById("cut-mirror"), note = document.getElementById("cut-mirror-note");
  btn.disabled = !hs.length;
  note.textContent = hs.length ? "defaults, the mirror planes: " + hs.map(h => `${h.value.view.axis.toUpperCase()} ${h.value.view.at} m` +
    (h.by === "owner" ? " (yours)" : ` (${Math.round(100 * h.value.skin)} %)`)).join(", ") : "";
  let moved = false;
  for (const h of hs) {
    const ax = h.value.view.axis, c = cut[ax];
    if (!c || move === "none" || (c.placed && move !== "all") || c.pos === h.value.view.at) continue;
    c.pos = h.value.view.at;
    c.placed = false;
    document.getElementById("pos-" + ax).value = c.pos;
    document.getElementById("val-" + ax).value = c.pos.toFixed(2);
    moved = true;
  }
  if (moved) { applyCutaway(); sharePublish("view"); wakeRender(); }
}
document.getElementById("cut-mirror").addEventListener("click", () => mirrorPlanes(shownAnalysis, "all"));

function showAnalysis(a) {
  shownAnalysis = a;
  try { compRead(); } catch (e) { /* the build panel isn't built yet */ }
  mirrorPlanes(a, share && share.hold ? "none" : "unplaced");   // (applying a shared view: its planes are as the other page has them)
  if (zonePreset) {
    zonePreset = false;
    const q = new URLSearchParams(location.search);
    if (q.has("zonecut")) document.getElementById("zone-cut").checked = true;
    const want = (q.get("zones") || "").split(",").filter(Boolean);
    if (want.length && a.overlay) {
      zoneSel = a.overlay.rooms.filter(r => want.includes(r.label))
        .map(r => ({ label: r.label, keys: new Set(r.cells.map(cellKey)) }));
    }
  }
  const out = document.getElementById("analysis");
  out.textContent = a.text;
  out.hidden = false;
  if (a.overlay) drawOverlay(a.overlay); else clearOverlay();
  placeFilter = null; deckFilter = null;
  if (document.getElementById("place-note")) document.getElementById("place-note").textContent = "";
  fillDeckBar();
  fillSectionTable();
  fillRoomTable();
  fillZoneTable();
  fillStats();
}

async function analyse(force = false) {
  if (!currentSrc) return;
  const key = viewKey || currentSrc, src = currentSrc;
  const btn = document.getElementById("analyse"), st = document.getElementById("analysis-status");
  if (!force && analysisCache.has(key)) {
    showAnalysis(analysisCache.get(key));
    st.textContent = "analysed (kept)";
    return;
  }
  btn.disabled = true;
  st.textContent = "Analysing ...";
  const t = performance.now();
  try {
    const res = await fetch("/api/analysis?src=" + encodeURIComponent(src) + (force ? "&fresh=1" : ""));
    const a = await res.json();
    if (a.error) { if (viewKey === key) st.textContent = a.error; return; }
    analysisCache.set(key, a);
    if (viewKey !== key) return;          // the view changed meanwhile: it's kept for when it's back
    showAnalysis(a);
    st.textContent = `done in ${((performance.now() - t) / 1000).toFixed(1)} s`;
  } catch (e) {
    if (viewKey === key) st.textContent = "failed: " + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function load(src, opts = {}) {
  status.textContent = "Loading " + (opts.label || src) + " ...";
  currentSrc = src;
  shownStamp = Date.now();
  viewKey = opts.analysisKey || src;
  if (!opts.asBuild) {                                 // a new source: its design fills the Build panel
    designSrc = src;
    buildSrc = null;
    analysisCache.clear();                             // a new source: its analyses and view settings start over
    zoneSel = [];
    document.getElementById("zone-cut").checked = false;
    document.getElementById("view-switch").hidden = true;
    designReady = loadDesign(src);
  }
  clearOverlay();
  document.getElementById("analysis").hidden = true;
  document.getElementById("analysis-status").textContent = "";
  document.getElementById("analyse").disabled = false;
  const sameDesign = !!opts.asBuild;                  // switching views: the cutaway stays where it is
  const res = await fetch("/api/scene?src=" + encodeURIComponent(src));
  const s = await res.json();
  if (s.error) { status.textContent = s.error; return; }
  sceneSkins = s.skins || {};
  sceneScreens = s.screens || null;
  await fetchMeshes([...new Set(Object.entries(s.keys).filter(([, v]) => v.mesh).map(([k, v]) => v.model ?? k))]);
  clearDesign();
  const m4 = new THREE.Matrix4(), col = new THREE.Color();
  let n = 0;
  for (const [key, v] of Object.entries(s.keys)) {
    let geo = meshCache.get((v.model ?? key) + "|" + detail);
    if (!geo) {
      const cell = v.cell;
      geo = new THREE.BoxGeometry(v.size[0] * cell * 0.98, v.size[1] * cell * 0.98, v.size[2] * cell * 0.98);
    }
    const game = !!geo.userData.matIds;                // a complete model: the game's materials and paint
    const pattern = game && !!v.o;                     // an armour face tile: its pattern cell per instance
    if (pattern) {
      const g = new THREE.BufferGeometry();
      for (const [name, a] of Object.entries(geo.attributes)) g.setAttribute(name, a);
      g.setIndex(geo.index);
      for (const grp of geo.groups) g.addGroup(grp.start, grp.count, grp.materialIndex);
      g.userData = geo.userData;
      g.setAttribute("seOffset", new THREE.InstancedBufferAttribute(new Float32Array(v.o.flat()), 2));
      geo = g;
    }
    let mat;
    if (game) mat = geo.userData.matIds.map(id => gameMaterial(id, false, pattern, v.skin || "", emitOf(v)));
    else {
      mat = new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.15, flatShading: !geo.userData.smooth,
        side: THREE.DoubleSide, transparent: v.glass, opacity: v.glass ? 0.45 : 1, clippingPlanes: solidPlanes });
      mat.onBeforeCompile = dropBackFacesOnCut;
      solidMats.push(mat);
    }
    let fmat;
    if (game) fmat = geo.userData.matIds.map(id => gameMaterial(id, true, pattern, v.skin || "", emitOf(v)));
    else {
      fmat = new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.15, flatShading: !geo.userData.smooth,
        side: THREE.DoubleSide, transparent: true, opacity: fadeOpacity, depthWrite: true,
        clippingPlanes: fadedPlanes, clipIntersection: true });
      fadedMats.push(fmat);
    }
    // Moving parts posed as saved (look.py): each subpart with a correction is drawn on its own, its instances'
    // matrices times their corrections; the rest of the model as one.
    const views = [];
    if (v.poses && geo.userData.parts) {
      const subs = new Map();
      geo.userData.parts.forEach(([m, first, count, sub], gi) => {
        const at = Object.keys(v.poses).includes(sub ?? "") ? sub : "";
        if (!subs.has(at)) subs.set(at, []);
        subs.get(at).push(geo.groups[gi]);
      });
      for (const [sub, groups] of subs) {
        const g = new THREE.BufferGeometry();
        for (const [name, a] of Object.entries(geo.attributes)) g.setAttribute(name, a);
        g.setIndex(geo.index);
        for (const grp of groups) g.addGroup(grp.start, grp.count, grp.materialIndex);
        g.userData = geo.userData;
        views.push({ geo: g, corr: sub ? v.poses[sub] : null });
      }
    } else views.push({ geo, corr: null });
    const c4 = new THREE.Matrix4();
    for (const view of views) {
      const im = new THREE.InstancedMesh(view.geo, mat, v.m.length);
      v.m.forEach((m, i) => {
        m4.set(m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[8], m[9], m[10], m[11], 0, 0, 0, 1);
        const c = view.corr && view.corr[i];
        if (c) m4.multiply(c4.set(c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9], c[10], c[11], 0, 0, 0, 1));
        im.setMatrixAt(i, m4);
        // a game material reads the raw ColorMaskHSV from the instance colour; anything else shows the colour
        if (game) im.setColorAt(i, col.setRGB(v.k[i][0], v.k[i][1], v.k[i][2]));
        else im.setColorAt(i, col.setRGB(v.c[i][0], v.c[i][1], v.c[i][2], THREE.SRGBColorSpace));
      });
      im.instanceMatrix.needsUpdate = true;
      if (im.instanceColor) im.instanceColor.needsUpdate = true;
      im.userData.key = key;
      im.userData.orig = im.instanceMatrix.array.slice();        // the zone cutaway hides and restores from these
      im.userData.info = { size: v.size, cell: v.cell };
      design.add(im);
      // the faded twin: the same instances, only the cut side, see-through and never hiding what's behind it
      const fim = new THREE.InstancedMesh(view.geo, fmat, v.m.length);
      fim.instanceMatrix = im.instanceMatrix;
      fim.instanceColor = im.instanceColor;
      fim.renderOrder = 1;
      fim.visible = false;
      fim.userData.faded = true;
      design.add(fim);
      fadedMeshes.push(fim);
    }
    n += v.m.length;
  }
  document.getElementById("info").innerHTML =
    `<b>${s.name || "(unnamed)"}</b>${s.author ? " by " + s.author : ""}<br>${s.blocks} blocks, ${s.grids} grid${s.grids > 1 ? "s" : ""}, ${s.types ?? Object.keys(s.keys).length} block types`;
  status.textContent = `${s.blocks} blocks drawn. Drag to orbit, right-drag to pan, wheel to zoom.`;
  const turned = setDesignFrame(s.frame);
  if (!opts.keepCamera || turned) frame();
  drawScreens();
  drawStations();
  rangeCutaway(sameDesign);
  // automatic, by the setting (kept per view: analysisCache); a kept analysis shows again whatever the setting
  if (autoAnalyse === "always" || (autoAnalyse === "limit" && s.blocks <= autoLimit) || analysisCache.has(viewKey || currentSrc)) analyse();
  else document.getElementById("analysis-status").textContent = autoAnalyse === "never" ? "not analysed (automatic analysis is off)"
    : `not analysed (${s.blocks} blocks, over the limit of ${autoLimit})`;
  sharePublish("design"); sharePublish("view");
}

let sourceList = [];
function sourceWords(s) {                  // a source's searchable words: its name split at _ - and capitals, its group, details
  const name = s.name.replace(/[_\-.]+/g, " ").replace(/([a-z0-9])([A-Z])/g, "$1 $2");
  return (name + " " + s.name + " " + s.group + " " + (s.detail || "") + " " + s.src).toLowerCase();
}
function filterSources(query) {            // hide the options (and empty groups) that don't match every word
  const words = query.toLowerCase().split(/\s+/).filter(Boolean);
  const sel = document.getElementById("source");
  const by = new Map(sourceList.map(s => [s.src, sourceWords(s)]));
  for (const g of sel.querySelectorAll("optgroup")) {
    let any = false;
    for (const o of g.querySelectorAll("option")) {
      const ok = !words.length || words.every(w => (by.get(o.value) || "").includes(w));
      o.hidden = !ok;
      any = any || ok;
    }
    g.hidden = !any;
  }
}

async function sources(keep) {
  const list = await (await fetch("/api/sources")).json();
  const sel = document.getElementById("source");
  const groups = {};
  sel.innerHTML = '<option value="">Choose a blueprint ...</option>';
  for (const s of list) {
    let g = groups[s.group];
    if (!g) { g = groups[s.group] = document.createElement("optgroup"); g.label = s.group; sel.appendChild(g); }
    const o = document.createElement("option");
    o.value = s.src;
    o.textContent = s.name + (s.detail ? " (" + s.detail + ")" : "");
    g.appendChild(o);
  }
  sourceList = list;
  if (keep) { sel.value = keep; return; }
  sel.addEventListener("change", () => { if (sel.value) load(sel.value); });
  const find = document.getElementById("source-find");
  find.addEventListener("input", () => filterSources(find.value));
  find.addEventListener("keydown", ev => {
    if (ev.key !== "Enter") return;
    const first = [...sel.querySelectorAll("option")].find(o => o.value && !o.hidden);
    if (first) { sel.value = first.value; load(first.value); }
  });
  const pre = new URLSearchParams(location.search).get("src");
  if (pre) sel.value = pre;
}

// any file with grids: the server converts it (convert.py) and lists what it held under "Loaded files"
async function loadFile(file) {
  const st = document.getElementById("file-status");
  st.textContent = "Converting " + file.name + " ...";
  const form = new FormData();
  form.append("file", file);
  try {
    const res = await fetch("/api/upload", { method: "POST", body: form });
    const r = await res.json();
    if (r.error) { st.textContent = r.error; return; }
    st.textContent = `${r.kind}: ${r.sources.length} design${r.sources.length === 1 ? "" : "s"}`;
    await sources(r.sources[0].src);
    load(r.sources[0].src);
  } catch (e) {
    st.textContent = "failed: " + e.message;
  }
}
document.getElementById("load-file").addEventListener("click", () => document.getElementById("file-input").click());
document.getElementById("file-input").addEventListener("change", e => { if (e.target.files[0]) loadFile(e.target.files[0]); e.target.value = ""; });

async function knobs() {
  const sc = await (await fetch("/api/schema")).json();
  const host = document.getElementById("knobs");
  for (const [stage, spec] of Object.entries(sc.knobs)) {
    const d = document.createElement("details");
    const sm = document.createElement("summary");
    sm.textContent = spec.label;
    d.appendChild(sm);
    for (const k of spec.knobs) {
      const row = document.createElement("div");
      row.className = "knob";
      const id = "knob-" + stage + "-" + k.id;
      const lab = document.createElement("label");
      lab.htmlFor = id; lab.textContent = k.label; lab.title = k.help || "";
      // the corpus's range for this knob (calibrate.py per class; space.py per zone)
      const by = k.learned && (k.learned.by_class || k.learned.by_zone);
      if (by) {
        const lines = Object.entries(by).map(([c, [lo, med, hi]]) => `${c}: ${med} (${lo}–${hi})`);
        lab.title = (lab.title ? lab.title + "\n\n" : "") + `Learned from the corpus (${k.learned.measure}), median (10th–90th percentile):\n` + lines.join("\n");
        lab.textContent += " ◦";
      }
      let input;
      if (k.type === "range") {
        input = document.createElement("input"); input.type = "range";
        input.min = k.range[0]; input.max = k.range[1]; input.step = k.step || 0.01; input.value = k.default;
      } else if (k.type === "int") {
        input = document.createElement("input"); input.type = "number";
        input.min = k.range[0]; input.max = k.range[1]; input.value = k.default;
      } else if (k.type === "bool") {
        input = document.createElement("input"); input.type = "checkbox"; input.checked = !!k.default;
      } else if (k.type === "colour") {
        input = document.createElement("input"); input.type = "color"; input.value = k.default;
      } else if (k.type === "choice") {
        input = document.createElement("select");
        let choices = k.choices || [];
        if (k.source === "classes") choices = Object.keys(sc.classes).filter(c => !c.startsWith("_"));
        if (k.source === "sub_classes") choices = Object.values(sc.classes).flatMap(c => Object.keys(c.sub_classes || {}));
        if (k.source === "styles") choices = ["source", ...(sc.styles || []).map(s => s.id)];
        for (const c of choices) { const o = document.createElement("option"); o.textContent = c; input.appendChild(o); }
        input.value = k.default;
      } else if (k.type === "set" && k.source === "dlcs") {
        input = document.createElement("span"); input.className = "note";
        input.textContent = `all ${(sc.dlcs || []).length} (Build panel)`;
      } else if (k.type === "layers" && (k.source === "styles" || k.source === "rules")) {
        input = document.createElement("span"); input.className = "note"; input.textContent = "layers (Build panel)";
      } else {
        input = document.createElement("span"); input.className = "note"; input.textContent = "(" + k.type + ")";
      }
      input.id = id;
      if (input.tagName !== "SPAN") input.disabled = true;
      row.append(lab, input);
      d.appendChild(row);
    }
    host.appendChild(d);
  }
}

// ---- the Build panel (phase 2): targets, fidelity, the build, and the engine's pause report with its options
let designSrc = null, buildSrc = null, designInfo = null, buildCount = 0;
// generation chains (chains.py): the source, then each generation built from the one before it, with its own
// settings. shownGen: 0 the source, n a generation, -1 a working copy (a live step, hand edits, a restored build);
// baseGen: the generation a working copy came from; panelSrc: the design the panel's read-only values are of (a
// generation's parent, when one is selected); originRows: the source's own values, for reference
let chain = null, shownGen = 0, baseGen = 0, panelSrc = null, originRows = null;
const MODES = [["x", "×"], ["+%", "+%"], ["-%", "−%"], ["+", "+"], ["-", "−"], ["=", "="]];
const LABELS = { "accel.forward": "Forward accel.", "accel.back": "Reverse accel.", "accel.left": "Left accel.",
  "accel.right": "Right accel.", "accel.up": "Up accel.", "accel.down": "Down accel.", power: "Power", storage: "Batteries",
  h2: "Hydrogen", o2: "Oxygen", cargo: "Cargo", turrets: "Turrets", weapons: "Fixed weapons", drills: "Drills",
  welders: "Welders", grinders: "Grinders", refineries: "Refineries", assemblers: "Assemblers", crew: "Crew places" };

function fmt(v, unit) {
  if (v === null || v === undefined) return "–";
  const a = Math.abs(v);
  const s = unit === "L" ? (a >= 1e6 ? (v / 1e6).toFixed(2) + " ML" : (v / 1e3).toFixed(0) + " kL")
    : unit === "" ? String(Math.round(v)) : (a >= 100 ? v.toFixed(0) : v.toFixed(2)) + " " + unit;
  return s;
}

function specOf(mode, n) {
  if (isNaN(n)) return null;
  return { x: "x" + n, "+%": "+" + n + "%", "-%": "-" + n + "%", "+": "+" + n, "-": "-" + n, "=": "=" + n }[mode];
}

function wantedOf(v, mode, n) {
  if (isNaN(n)) return v;
  return { x: v * n, "+%": v * (1 + n / 100), "-%": v * (1 - n / 100), "+": v + n, "-": v - n, "=": n }[mode];
}

function rowChanged(mode, n) {
  return !isNaN(n) && !((mode === "x" && n === 1) || (["+%", "-%", "+", "-"].includes(mode) && n === 0));
}

async function loadDesign(src) {
  const st = document.getElementById("design-status");
  document.getElementById("build-controls").hidden = true;
  document.getElementById("gen-bar").hidden = true;             // a new source: nothing generated from it yet
  clearMsg();
  document.getElementById("view-switch").hidden = true;
  document.getElementById("build-result").innerHTML = "";
  st.textContent = "Reading the design (the first time takes a moment) ...";
  designInfo = null;
  fixGrow = null;
  showGrow();
  live.cur = live.anchor = null; live.steps = 0; live.history = []; live.panel = null; liveUI();
  chain = null; shownGen = 0; baseGen = 0; panelSrc = null; originRows = null; viewUI();
  try {
    const d = await (await fetch("/api/design?src=" + encodeURIComponent(src))).json();
    if (src !== designSrc) return;                     // another source was loaded meanwhile
    if (d.error) { st.textContent = d.error; return; }
    designInfo = d;
    panelSrc = src;
    originRows = Object.fromEntries(d.rows.map(r => [r.target, r.value]));
    fillDesign(d, null);
    document.getElementById("build-controls").hidden = false;
    document.getElementById("gen-bar").hidden = false;
    presetBuild();
    restoreSessionIfAny();
    sharePublish("design");
  } catch (e) {
    st.textContent = "failed: " + e.message;
  }
}

// the panel on another design: a selected generation's settings are relative to its parent, so the read-only values
// become the parent's (the source's own shown beside them where they differ)
async function rebase(src) {
  if (!src || panelSrc === src) return true;
  const st = document.getElementById("design-status");
  st.textContent = "Reading the generation's parent ...";
  const d = await (await fetch("/api/design?src=" + encodeURIComponent(src))).json();
  if (d.error) { st.textContent = d.error; return false; }
  designInfo = d;
  panelSrc = src;
  fillDesign(d, src === designSrc ? null : originRows);
  return true;
}

function fillDesign(d, orig) {
  const st = document.getElementById("design-status");
  {
    st.textContent = `${d.name}: ${d.class}, ${d.grid} grid, ${d.sub_class}; ${d.mass_t.toFixed(0)} t` +
      (orig ? " (the shown generation's parent: its settings are relative to this)" : "");
    designOrig = orig || null;
    tgtReset();
    fillTargetRows(d.rows, orig);
    loadStretchCuts();
    loadBayCuts();
    sunZoneList(d);
    hostList(d);
    thrustTable(d.thrusters || {});
    const sr = document.getElementById("stage-rows");
    sr.innerHTML = "";
    for (const stage of d.stage_order) {
      const div = document.createElement("div");
      div.className = "knob";
      div.innerHTML = `<label for="sf-${stage}">${stage}</label><input type="checkbox" id="sfo-${stage}" aria-label="Override ${stage}">
        <input type="range" id="sf-${stage}" min="0" max="1" step="0.05" value="1" disabled>
        <input type="number" id="sfv-${stage}" min="0" max="1" step="0.05" value="1.00" disabled aria-label="${stage} fidelity value">`;
      const cb = div.querySelector("input[type=checkbox]"), rg = div.querySelector("input[type=range]");
      const nv = div.querySelector("input[type=number]");
      // hover help: what the stage covers and what each tier lets it do; the value's own tier on the slider
      div.querySelector("label").title = stageHelp(stage, d);
      cb.title = `Override the master fidelity for the ${stage} stage`;
      const tip = () => { rg.title = nv.title = tierHelp(parseFloat(rg.value), stage, d); };
      cb.addEventListener("change", () => { rg.disabled = nv.disabled = !cb.checked; });
      // the slider and the typed value follow each other (as the master fidelity's do)
      rg.addEventListener("input", () => { nv.value = parseFloat(rg.value).toFixed(2); tip(); });
      nv.addEventListener("input", () => { const v = parseFloat(nv.value); if (!isNaN(v)) rg.value = Math.min(1, Math.max(0, v)); tip(); });
      nv.addEventListener("change", () => { nv.value = parseFloat(rg.value).toFixed(2); });
      tip();
      sr.appendChild(div);
    }
    sfGrids(d);
    shipsList(d);
    compRead();
    fillBlocks(d.blocks);
    fillRules(d.placement);
    fillCeilings(d.placement.ceiling);
  }
}


function fillTargetRows(rows, orig) {        // the target table: a grid's measured values, its change and wanted
  const tb = document.querySelector("#targets tbody");
  tb.innerHTML = "";
  for (const r of rows || []) {
    const tr = document.createElement("tr");
    tr.dataset.target = r.target;
    tr.dataset.value = r.value;
    tr.dataset.unit = r.unit;
    const sel = MODES.map(([k, l]) => `<option value="${k}">${l}</option>`).join("");
    const o = orig && orig[r.target] !== undefined && Math.abs(orig[r.target] - r.value) > 1e-9
      ? `<span class="orig" title="The original source's value">source ${fmt(orig[r.target], r.unit)}</span>` : "";
    tr.innerHTML = `<td>${LABELS[r.target] || r.target}</td><td class="num">${fmt(r.value, r.unit)}${o}</td>
      <td><select aria-label="${LABELS[r.target]} change">${sel}</select></td>
      <td><input type="number" step="any" value="1" aria-label="${LABELS[r.target]} amount"></td><td class="num wanted"></td>`;
    const s = tr.querySelector("select"), i = tr.querySelector("input");
    const upd = () => {
      const n = parseFloat(i.value);
      tr.querySelector(".wanted").textContent = rowChanged(s.value, n) ? fmt(wantedOf(r.value, s.value, n), r.unit) : "";
      tr.classList.toggle("changed", rowChanged(s.value, n));
    };
    s.addEventListener("change", () => { i.value = s.value === "x" ? 1 : s.value === "=" ? r.value.toPrecision(4) : 0; upd(); });
    i.addEventListener("input", upd);
    tb.appendChild(tr);
  }
}

// ---- targets on the selected grid (the owner, 2026-10-01: "The selected grid is the one whose knobs, targets and
// rules the side panel edits"): the Grid picker's grid has the target table and Crew and passengers; each grid keeps
// its own, sent as "grid:G:..." (reproduce.grid_split: a docked craft is built on its own, clear of its carrier).
// "" is the main grid's; null a grid that can't take targets yet (a joint's sub-grid)
const gridTargets = { "": {} }, gridComp = { "": [] }, gridRowsCache = {};
let tgtGrid = "", tgtLoading = false, designOrig = null;
function tgtReset() {
  for (const k of Object.keys(gridTargets)) delete gridTargets[k];
  for (const k of Object.keys(gridComp)) delete gridComp[k];
  gridTargets[""] = {}; gridComp[""] = []; tgtGrid = ""; tgtLoading = false;
  document.getElementById("targets").hidden = false;
  document.getElementById("comp-box").hidden = false;
  document.getElementById("comp-read").hidden = false;
  tgtScope();
}
function tgtKeyOf(sel) {                   // the picker's value: "" (the main grid), a docked craft's root, or null
  if (sel === "" || !designInfo) return "";
  const g = (designInfo.grid_tree || []).find(x => String(x.index) === String(sel));
  if (!g || g.role === "main") return "";
  return (designInfo.ships || []).some(s => String(s.index) === String(sel)) ? String(sel) : null;
}
function tgtTableRead() {
  const out = {};
  for (const tr of document.querySelectorAll("#targets tbody tr")) {
    const mode = tr.querySelector("select").value, n = parseFloat(tr.querySelector("input").value);
    if (rowChanged(mode, n)) out[tr.dataset.target] = specOf(mode, n);
  }
  return out;
}
function tgtSave() {                       // the table and the crew controls into the selected grid's
  if (tgtGrid === null || tgtLoading) return;
  gridTargets[tgtGrid] = tgtTableRead();
  gridComp[tgtGrid] = compRequest();
}
function setTargetRow(tr, spec) {
  const m = spec && /^(x|\+|-|=)?([0-9.]+)(%)?$/.exec(spec);
  tr.querySelector("select").value = m ? (m[1] === "x" ? "x" : m[1] === "=" ? "=" : (m[1] || "=") + (m[3] ? "%" : "")) : "x";
  tr.querySelector("input").value = m ? m[2] : 1;
  tr.querySelector("input").dispatchEvent(new Event("input"));
}
function tgtFill() {                       // the selected grid's values into the table and the crew controls
  if (tgtGrid === null) return;
  for (const tr of document.querySelectorAll("#targets tbody tr")) setTargetRow(tr, (gridTargets[tgtGrid] || {})[tr.dataset.target]);
  compShow(gridComp[tgtGrid] || []);
}
function tgtScope(extra) {
  const set = Object.keys(gridTargets).filter(g => g !== "" && (Object.keys(gridTargets[g]).length || (gridComp[g] || []).length));
  const name = g => ((designInfo?.grid_tree || []).find(x => String(x.index) === g) || {}).name || "grid";
  document.getElementById("grid-scope").textContent = (tgtGrid === null
    ? "Targets on a joint's sub-grid aren't built yet: pick the main grid or a docked craft for them (this grid's own fidelity is under Per-stage fidelity)."
    : tgtGrid === "" ? (set.length ? "Targets and crew below: the main grid's." : "")
    : `Targets and crew below: grid ${tgtGrid}'s (${name(tgtGrid)}), measured on its own; a build makes it on its own, kept clear of the carrier. The other knobs act on the main grid.`)
    + (extra ? " " + extra : "")
    + (set.length ? ` Docked craft with targets: ${set.map(g => g + " (" + name(g) + ")").join(", ")}.` : "");
}
async function tgtSwitch(sel) {
  tgtSave();
  const k = tgtKeyOf(sel);
  tgtGrid = k;
  document.getElementById("targets").hidden = k === null;
  document.getElementById("comp-box").hidden = k === null;
  document.getElementById("comp-read").hidden = k !== "";      // (the analysis's reading is the main grid's)
  if (k === null) { tgtScope(); return; }
  if (k === "") {
    fillTargetRows(designInfo.rows, designOrig);
  } else {
    const key = designSrc + "|" + k;
    if (!gridRowsCache[key]) {
      tgtLoading = true;
      tgtScope("Reading its design...");
      try {
        const j = await (await fetch(`/api/grid-rows?src=${encodeURIComponent(designSrc)}&grid=${k}`)).json();
        if (j.error) throw new Error(j.error);
        gridRowsCache[key] = j.rows;
      } catch (e) {
        tgtLoading = false;
        if (tgtGrid === k) { tgtScope("Couldn't read it: " + e.message); document.getElementById("targets").hidden = true; }
        return;
      }
      tgtLoading = false;
      if (tgtGrid !== k) return;           // (another grid picked meanwhile)
    }
    fillTargetRows(gridRowsCache[key], null);
  }
  gridTargets[k] = gridTargets[k] || {};
  tgtFill();
  tgtScope();
}
function tgtAll() {                        // every grid's targets, for the request
  tgtSave();
  const out = {};
  for (const [g, t] of Object.entries(gridTargets)) for (const [k, v] of Object.entries(t)) out[g === "" ? k : `grid:${g}:${k}`] = v;
  return out;
}
function compAll() {                       // every grid's crew and passengers, for the request
  tgtSave();
  const out = [];
  for (const [g, a] of Object.entries(gridComp)) for (const x of a) out.push(g === "" ? x : `grid:${g}:${x}`);
  return out;
}
function tgtApply(targets) {               // a request's targets back, by grid (the thrust pins are the thrust table's)
  for (const k of Object.keys(gridTargets)) delete gridTargets[k];
  gridTargets[""] = {};
  for (const [k, v] of Object.entries(targets || {})) {
    const m = /^grid:(\d+):(.+)$/.exec(k);
    if (m) (gridTargets[m[1]] = gridTargets[m[1]] || {})[m[2]] = v;
    else if (!k.startsWith("thrusters.")) gridTargets[""][k] = v;
  }
  tgtFill();
  tgtScope();
}


// ---- per-grid fidelity (the owner, 2026-10-01: "fidelity is set at three levels"): the stage rows show the selected
// grid's settings ("" every grid: the stage overrides over the master); each grid's own fidelity and stage overrides
// go over those, sent as "grid:G" and "grid:G:STAGE" in the request's stages (engine.run)
const fidModel = { "": { master: null, stages: {} } };
let sfGridSel = "";
function sfSave() {
  const m = fidModel[sfGridSel] || (fidModel[sfGridSel] = { master: null, stages: {} });
  m.stages = {};
  for (const stage of (designInfo?.stage_order || [])) {
    const cb = document.getElementById("sfo-" + stage);
    if (cb && cb.checked) m.stages[stage] = parseFloat(document.getElementById("sf-" + stage).value);
  }
  if (sfGridSel !== "") m.master = document.getElementById("sfgo").checked ? parseFloat(document.getElementById("sfg").value) : null;
}
function sfLoad() {
  const m = fidModel[sfGridSel] || { master: null, stages: {} };
  for (const stage of (designInfo?.stage_order || [])) {
    const cb = document.getElementById("sfo-" + stage);
    if (!cb) continue;
    const v = m.stages[stage];
    cb.checked = v !== undefined; cb.dispatchEvent(new Event("change"));
    const rg = document.getElementById("sf-" + stage);
    rg.value = v !== undefined ? v : 1; rg.dispatchEvent(new Event("input"));
  }
  const row = document.getElementById("sf-gridmaster"), go = document.getElementById("sfgo");
  row.hidden = sfGridSel === "";
  go.checked = m.master !== null && m.master !== undefined;
  document.getElementById("sfg").disabled = document.getElementById("sfgv").disabled = !go.checked;
  document.getElementById("sfg").value = go.checked ? m.master : 1;
  document.getElementById("sfgv").value = parseFloat(document.getElementById("sfg").value).toFixed(2);
  const set = Object.keys(fidModel).filter(k => k !== "" && (fidModel[k].master != null || Object.keys(fidModel[k].stages).length));
  document.getElementById("sf-grid-note").textContent = set.length ? "grids with their own settings: " + set.map(k => "grid " + k).join(", ") : "";
}
function sfGrids(d) {                     // the picker: the design's grid tree, the main grid first, each under its parent
  const sel = document.getElementById("sf-grid");
  sel.innerHTML = '<option value="">every grid</option>';
  const tree = d.grid_tree || [], kids = new Map();
  for (const g of tree) { const p = g.parent ?? (g.role === "main" ? -1 : (tree.find(x => x.role === "main") || {}).index); if (!kids.has(p)) kids.set(p, []); kids.get(p).push(g); }
  const add = (g, depth) => {
    const o = document.createElement("option");
    o.value = String(g.index);
    o.textContent = "\u00a0\u00a0".repeat(depth) + `${g.index}: ${g.name || "grid"} (${g.role}, ${g.size}, ${g.blocks} blocks)`;
    sel.appendChild(o);
    for (const c of kids.get(g.index) || []) add(c, depth + 1);
  };
  for (const g of kids.get(-1) || []) add(g, 0);
  for (const g of tree) if (![...sel.options].some(o => o.value === String(g.index))) add(g, 0);   // anything unparented
  for (const k of Object.keys(fidModel)) delete fidModel[k];
  fidModel[""] = { master: null, stages: {} };
  sfGridSel = "";
  sel.value = "";
  sfLoad();
}
document.getElementById("sf-grid").addEventListener("change", e => { sfSave(); sfGridSel = e.target.value; sfLoad(); tgtSwitch(e.target.value); });
document.getElementById("sfgo").addEventListener("change", e => {
  document.getElementById("sfg").disabled = document.getElementById("sfgv").disabled = !e.target.checked; sfSave(); sfLoad();
});
document.getElementById("sfg").addEventListener("input", e => { document.getElementById("sfgv").value = parseFloat(e.target.value).toFixed(2); sfSave(); });
document.getElementById("sfgv").addEventListener("input", e => { const v = parseFloat(e.target.value); if (!isNaN(v)) document.getElementById("sfg").value = Math.min(1, Math.max(0, v)); sfSave(); });
function sfRequest() {                    // the request's stages: every grid's overrides, then each grid's own
  sfSave();
  const out = Object.assign({}, fidModel[""].stages);
  for (const [k, m] of Object.entries(fidModel)) {
    if (k === "") continue;
    if (m.master !== null && m.master !== undefined) out["grid:" + k] = m.master;
    for (const [s, v] of Object.entries(m.stages)) out[`grid:${k}:${s}`] = v;
  }
  return out;
}
function sfApply(stages) {                // a request's stages back into the model and the rows
  for (const k of Object.keys(fidModel)) delete fidModel[k];
  fidModel[""] = { master: null, stages: {} };
  for (const [k, v] of Object.entries(stages || {})) {
    const m = /^grid:(\d+)(?::(.+))?$/.exec(k);
    if (!m) { fidModel[""].stages[k] = v; continue; }
    const g = fidModel[m[1]] || (fidModel[m[1]] = { master: null, stages: {} });
    if (m[2]) g.stages[m[2]] = v; else g.master = v;
  }
  sfLoad();
}


// ---- the ship complement (plan Phase 3): the docked craft, their names, how many to keep (reproduce.ship_complement)
let shipsInfo = [];
function shipsList(d) {
  shipsInfo = d.ships || [];
  const box = document.getElementById("ships-box"), tb = document.querySelector("#ships-list tbody");
  box.hidden = !shipsInfo.length;
  tb.innerHTML = "";
  const craft = (((shownAnalysis || {}).report || {}).modules || {}).docked?.craft || [];
  for (const s of shipsInfo) {
    const c = craft.find(x => x.index === s.index);
    const tr = document.createElement("tr");
    tr.dataset.grid = s.index;
    tr.title = c ? `${c.method} docking, ${c.inside ? "inside the hull's bounds" : "outside"}, at the ${c.at?.face || "?"} (station ${c.at?.station ?? "?"}); ` +
      `${c.length_m} x ${c.width_m} x ${c.height_m} m; ${c.class || ""} ${c.top_role || ""}` : `grid ${s.index}`;
    tr.innerHTML = `<td>${s.index}</td><td><input type="text" value="" aria-label="name of docked craft ${s.index}" style="width:100%"></td>
      <td class="note">${s.size}, ${s.blocks} blocks</td><td><label><input type="checkbox" class="ship-rm"> remove</label></td>`;
    tr.querySelector("input[type=text]").value = s.name || "";
    tr.querySelector("input[type=text]").addEventListener("input", shipsSummary);
    tr.querySelector(".ship-rm").addEventListener("change", shipsSummary);
    tb.appendChild(tr);
  }
  document.getElementById("ships-keep").value = shipsInfo.length;
  shipsSummary();
}
document.getElementById("ships-keep").addEventListener("input", shipsSummary);
function shipsRequest() {
  const out = [], keep = parseInt(document.getElementById("ships-keep").value);
  if (shipsInfo.length && Number.isFinite(keep) && keep < shipsInfo.length) out.push("ships:keep=" + Math.max(0, keep));
  for (const tr of document.querySelectorAll("#ships-list tbody tr")) {
    const s = shipsInfo.find(x => String(x.index) === tr.dataset.grid), name = tr.querySelector("input[type=text]").value.trim();
    if (tr.querySelector(".ship-rm").checked) out.push("ships:remove=" + tr.dataset.grid);
    else if (s && name && name !== (s.name || "")) out.push(`ships:name=${tr.dataset.grid}=${name}`);
  }
  return out;
}
function shipsSummary() {
  const n = shipsRequest().length;
  document.getElementById("ships-sum").textContent = shipsInfo.length ? `${shipsInfo.length} docked` + (n ? `, ${n} change${n === 1 ? "" : "s"}` : "") : "";
}
function shipsApply(auto) {                // a request's ship changes back into the list
  document.getElementById("ships-keep").value = shipsInfo.length;
  for (const tr of document.querySelectorAll("#ships-list tbody tr")) {
    const s = shipsInfo.find(x => String(x.index) === tr.dataset.grid);
    tr.querySelector(".ship-rm").checked = false;
    tr.querySelector("input[type=text]").value = (s && s.name) || "";
  }
  for (const x of auto || []) {
    if (x.startsWith("ships:keep=")) document.getElementById("ships-keep").value = x.slice(11);
    const rm = /^ships:remove=(\d+)$/.exec(x), nm = /^ships:name=(\d+)=(.*)$/.exec(x);
    const row = g => document.querySelector(`#ships-list tbody tr[data-grid="${g}"]`);
    if (rm && row(rm[1])) row(rm[1]).querySelector(".ship-rm").checked = true;
    if (nm && row(nm[1])) row(nm[1]).querySelector("input[type=text]").value = nm[2];
  }
  shipsSummary();
}


// ---- crew and passengers (the complement and its berthing tiers: reproduce.complement_arg, passes/berthing.py)
function compRead() {                     // the analysis's reading of the shown ship
  const hs = (((shownAnalysis || {}).report || {}).hypotheses || []).filter(h => h.kind === "complement");
  const get = s => (hs.find(h => h.subject === s && h.by === "owner") || hs.find(h => h.subject === s) || {}).value;
  const cw = get("crewing"), cr = get("crew"), px = get("passengers");
  const el = document.getElementById("comp-read");
  if (!cw && !cr) { el.textContent = "The analysis's reading shows here once the ship is analysed (View)."; return; }
  const bb = cr && cr.counts && cr.counts["beds by room"];
  el.textContent = `As built: ${cw ? cw.kind : "?"}` + (cw ? ` (${cw.why})` : "") +
    (cr ? `; crew ${cr.count}, ${cr.tier}` : "") + (px ? `; passengers ${px.count}, ${px.tier}` : "") +
    (bb && Object.keys(bb).length ? `; beds by room: ${Object.entries(bb).map(([k, v]) => k + " " + v).join(", ")}` : "");
}
function compRequest() {
  const out = [], c = document.getElementById("comp-crew").value, p = document.getElementById("comp-pax").value;
  if (c !== "" && Number.isFinite(+c)) out.push(`crew:${Math.max(0, Math.round(+c))}:${document.getElementById("comp-crew-tier").value}`);
  if (p !== "" && Number.isFinite(+p) && +p > 0) out.push(`passengers:${Math.round(+p)}:${document.getElementById("comp-pax-tier").value}`);
  return out;
}
function compSummary() {
  const r = compRequest();
  document.getElementById("comp-sum").textContent = r.map(x => x.split(":").slice(0, 2).join(" ")).join(", ");
}
function compApply(auto) {                 // a request's entries back, by grid; the selected grid's shown
  for (const k of Object.keys(gridComp)) delete gridComp[k];
  gridComp[""] = [];
  for (const x of auto || []) {
    const m = /^(?:grid:(\d+):)?((?:crew|passengers):\d+:.+)$/.exec(x);
    if (m) (gridComp[m[1] || ""] = gridComp[m[1] || ""] || []).push(m[2]);
  }
  compShow(gridComp[tgtGrid ?? ""] || []);
  tgtScope();
}
function compShow(auto) {
  document.getElementById("comp-crew").value = ""; document.getElementById("comp-pax").value = "";
  document.getElementById("comp-crew-tier").value = "standard"; document.getElementById("comp-pax-tier").value = "basic transport";
  for (const x of auto || []) {
    const m = /^(crew|passengers):(\d+):(.+)$/.exec(x);
    if (!m) continue;
    document.getElementById(m[1] === "crew" ? "comp-crew" : "comp-pax").value = m[2];
    document.getElementById(m[1] === "crew" ? "comp-crew-tier" : "comp-pax-tier").value = m[3];
  }
  compSummary();
}
for (const id of ["comp-crew", "comp-crew-tier", "comp-pax", "comp-pax-tier"])
  document.getElementById(id).addEventListener("input", compSummary);


// ---- a build request back into the panel (import, the last session, a recent build): every control it maps to
function applySettings(req) {
  const set = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined && v !== null) el.value = v; };
  set("fid", req.fidelity); set("fid-val", (+req.fidelity || 1).toFixed(2)); set("seed", req.seed);
  if ("symmetric" in req) document.getElementById("sym").checked = !!req.symmetric;
  if ("check" in req) document.getElementById("chk").checked = !!req.check;
  if (req.trace) set("trace-level", req.trace);
  const st = req.stretch || {};
  set("stretch-by", st.by || 0); set("bay-by", st.bay || 0); set("stretch-fit", st.fit || 0);
  stretchMoulded.checked = !!st.moulded;
  document.getElementById("stretch-fit").disabled = !st.moulded;
  document.getElementById("stretch-by").dispatchEvent(new Event("input"));
  for (const i of document.querySelectorAll("#stretch-zones input")) i.checked = (st.zone || []).includes(i.value);
  set("stretch-floor", st.floor === "copy" ? "copy" : "");
  set("stretch-runs", st.runs === "carry" || st.runs === "profile" ? st.runs : "");
  set("stretch-rooms", st.rooms === "enclosed" ? (st.walls === "across" ? "across" : "enclosed") : "");
  set("stretch-axis", st.axis || "");
  set("stretch-mirror", st.mirror === "one" ? "one" : "");
  if (st.at) { stretchWant = String(st.at); }
  loadStretchCuts();
  sfApply(req.stages);                       // every grid's stage overrides, and each grid's own (per-grid fidelity)
  tgtApply(req.targets);                     // every grid's targets: the request's, else unchanged
  for (const tr of document.querySelectorAll("#thrust-table tbody tr")) {      // pins and fills
    for (const i of tr.querySelectorAll("input")) {
      const v = (req.targets || {})[`thrusters.${tr.dataset.dir}.${i.dataset.type}`];
      i.value = v ? String(v).replace(/^=/, "") : "";
      i.classList.toggle("pinned", !!v);
    }
    const fill = (req.auto || []).find(x => x.startsWith(`fill:${tr.dataset.dir}=`) || x.startsWith("fill:all="));
    tr.querySelector("select").value = fill ? fill.split("=")[1] : "";
  }
  thrustSummary();
  set("conv-out", ""); set("mach-rooms", ""); set("vents-rooms", ""); set("vents-airlocks", ""); set("vents-join", ""); set("sun-wings", 0); set("sun-ends", "");
  for (const i of document.querySelectorAll("#sun-surf input")) i.checked = false;
  for (const i of document.querySelectorAll("#sun-zone-list input")) i.value = "";
  for (const g of SYM_KINDS) set("sym-" + g[0], "");
  let hosts = null;
  for (const x of req.auto || []) {
    if (x.startsWith("conveyors:")) set("conv-out", x.slice(10));
    if (x.startsWith("vents:")) { const v = x.slice(6); if (v.startsWith("min=")) { set("vents-rooms", "min"); set("vents-min", v.slice(4)); } else set("vents-rooms", v); }
    if (x.startsWith("conveyor-networks:")) set("vents-join", x.slice(18) === "join" ? "join" : "");
    if (x.startsWith("airlock-vents:")) set("vents-airlocks", x.slice(14));
    if (x.startsWith("machinery:")) set("mach-rooms", x.slice(10) === "both" ? "" : x.slice(10));
    if (x.startsWith("machinery-hosts:")) hosts = x.slice(16).split("+");
    if (x.startsWith("sunwings:")) set("sun-wings", x.slice(9));
    if (x.startsWith("sunends:")) set("sun-ends", x.slice(8));
    if (x.startsWith("sunzone:")) { const [k, v] = x.slice(8).split("="); set("sz-" + k, v); }
    if (x.startsWith("sunsurf:")) {
      const [k, v] = x.slice(8).split("=");
      for (const tr of document.querySelectorAll(`#sun-surf tbody tr${k === "all" ? "" : `[data-kind="${k}"]`}`))
        for (const i of tr.querySelectorAll("input")) i.checked = v.split("+").includes(i.value);
    }
    if (x.startsWith("sym:")) { const [g, v] = x.slice(4).split("="); set("sym-" + g, v); }
  }
  symSummary();
  sunSummary();
  shipsApply(req.auto);
  compApply(req.auto);
  for (const b of document.querySelectorAll("#mach-host-list input")) b.checked = hosts ? hosts.includes(b.value) : !!b.dataset.def;
  hostSummary();
  fixGrow = req.grow ? (Array.isArray(req.grow) ? req.grow : [req.grow]) : null;
  showGrow();
  // block styles and DLCs, placement rules: the layers the request names
  const bl = req.blocks;
  if (bl) {
    setDlcs(bl.dlcs === "all" || bl.dlcs === "none" ? bl.dlcs : bl.dlcs || "all");
    set("style", (bl.style || {}).global);
    for (const [lv, rows] of Object.entries(bl.style || {})) {
      if (lv === "global") continue;
      for (const tr of document.querySelectorAll(`#style-layers details[data-level="${lv}"] tr[data-name]`)) {
        if (tr.dataset.name in rows) tr.querySelector("select").value = rows[tr.dataset.name];
      }
    }
    blockSummary();
  }
  const pl = req.placement;
  if (pl) {
    for (const knob of ["access", "visibility"]) {
      for (const [lv, rows] of Object.entries(pl[knob] || {})) {
        if (lv === "global") setRule(knob, "global", "", rows);
        else for (const [name, v] of Object.entries(rows)) setRule(knob, lv, name, v);
      }
    }
    rulesSummary();
  }
}

// ---- the last session: the source and the panel's settings, kept in this browser and restored on a refresh
const SESSION_KEY = "se-generator.session";
let sessionRestore = null;                 // {src, request} waiting for its design to load
function saveSession() {
  sharePublish("design");
  if (!designSrc || !designInfo) return;
  try {
    let bp;
    try { bp = (JSON.parse(localStorage.getItem(SESSION_KEY) || "null") || {}).bp; } catch (e) { bp = undefined; }
    const req = panelSrc && panelSrc !== designSrc && chain && chain.gens.length ? chain.gens[0].request : buildRequest();
    localStorage.setItem(SESSION_KEY, JSON.stringify(Object.assign({ src: designSrc, request: req, saved: Date.now() },
      chain ? { chain: chain.id } : {}, bp ? { bp } : {})));
  }
  catch (e) { /* storage off: nothing kept */ }
}
let sessionTimer = null;
document.getElementById("build-controls").addEventListener("input", () => { clearTimeout(sessionTimer); sessionTimer = setTimeout(saveSession, 400); });
document.getElementById("build-controls").addEventListener("change", () => { clearTimeout(sessionTimer); sessionTimer = setTimeout(saveSession, 400); });
function restoreSessionIfAny() {           // after a design loads: its waiting settings, once
  if (!sessionRestore || sessionRestore.src !== designSrc) return;
  const r = sessionRestore;
  sessionRestore = null;
  try { applySettings(r.request); }
  catch (e) {                                        // a partial restore beats none: say what failed
    console.error("se-generator: restoring the settings failed:", e);
    document.getElementById("build-status").textContent = "couldn't restore every setting: " + e.message;
    return;
  }
  if (r.bp) { buildSrc = "file:" + r.bp; buildCount += 1; document.getElementById("view-switch").hidden = false; }
  if (r.chain) {                                     // its generation chain: the list is back, the source shown
    fetch("/api/chain?id=" + encodeURIComponent(r.chain)).then(x => x.json()).then(c => {
      if (c.error || c.source !== designSrc) return;
      chain = c;
      if (c.gens.length) { buildSrc = c.gens[c.gens.length - 1].src; document.getElementById("view-switch").hidden = false; }
      viewUI();
    }).catch(() => {});
  }
  viewUI();
  const st = document.getElementById("build-status");
  st.textContent = r.note || "settings restored from your last session";
  console.info("se-generator: " + st.textContent + ": " + JSON.stringify({ src: designSrc,
    stretch: stretchRequest(), targets: Object.keys(buildRequest().targets).length }));
}

// ---- recent builds (the server's list: up to 10, pinned ones kept): open one, pin it
async function recents() {
  const host = document.getElementById("recent-list");
  let list = [];
  try { list = await (await fetch("/api/recents")).json(); } catch (e) { list = []; }
  host.innerHTML = "";
  document.getElementById("recent-sum").textContent = list.length ? `${list.length}` : "none yet";
  for (const r of list) {
    const row = document.createElement("div");
    row.className = "recent";
    const pin = document.createElement("button");
    pin.type = "button";
    pin.className = "pin";
    pin.textContent = r.pinned ? "★" : "☆";
    pin.title = r.pinned ? "Pinned: never cleared. Click to unpin" : "Pin: keep it in the list for good";
    pin.addEventListener("click", async () => {
      await fetch("/api/recents/pin", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: r.id, pinned: !r.pinned }) });
      recents();
    });
    const open = document.createElement("button");
    open.type = "button";
    open.className = "open";
    open.innerHTML = `<b></b><span class="note"></span>`;
    open.querySelector("b").textContent = r.name;
    open.querySelector(".note").textContent = `${r.time} · ${r.summary}`;
    open.title = "Load this source with these settings (and show the ship it built)";
    open.addEventListener("click", () => openRecent(r));
    row.append(pin, open);
    host.appendChild(row);
  }
}
async function openRecent(r) {
  sessionRestore = { src: r.src, request: r.request, bp: r.bp, note: `settings from the recent build of ${r.time}` };
  if (r.src === designSrc && designInfo) { restoreSessionIfAny(); return; }
  const sel = document.getElementById("source");
  if (![...sel.options].some(o => o.value === r.src)) await sources(r.src);
  sel.value = r.src;
  load(r.src);
}

// ---- block style and DLC preferences (blockstyle.py): a preferred style, per-family overrides, the DLC filter
const STYLE_SOURCE = "source";
const LEVEL_LABEL = { class: "Per class", size: "Per grid size", grid: "Per grid role (main, modules, docked craft)",
  family: "Per family", purpose: "Per purpose", type: "Per block type", block: "Per block" };
function styleName(id) {
  if (id === STYLE_SOURCE) return "As the source";
  return (designInfo?.blocks.styles.find(s => s.id === id) || {}).name || (id.startsWith("mod:") ? "Mod: " + id.slice(4) : id);
}

function fillBlocks(b) {
  const sel = document.getElementById("style");
  sel.innerHTML = "";
  for (const st of [{ id: STYLE_SOURCE }, ...b.styles]) {
    const o = document.createElement("option");
    o.value = st.id;
    o.textContent = styleName(st.id) + (st.blocks ? ` (${st.blocks})` : "");
    sel.appendChild(o);
  }
  const host = document.getElementById("style-layers");
  host.innerHTML = "";
  for (const lv of b.levels) {
    const rows = b.layers[lv] || [];
    if (!rows.length) continue;
    const det = document.createElement("details");
    det.dataset.level = lv;
    det.innerHTML = `<summary>${LEVEL_LABEL[lv] || lv} <span class="note"></span></summary><table><tbody></tbody></table>`;
    const tb = det.querySelector("tbody");
    for (const r of rows) {
      const tr = document.createElement("tr");
      tr.dataset.name = r.name;
      const now = Object.entries(r.now).map(([st, n]) => `${n} ${styleName(st)}`).join(" · ");
      const label = lv === "block" ? r.name.split("/")[1] || r.name : r.name;
      const opts = [`<option value="">(inherit)</option>`, `<option value="${STYLE_SOURCE}">As the source</option>`,
        ...r.can.map(st => `<option value="${st}">${styleName(st)}</option>`)];
      tr.innerHTML = `<td title="${r.name}">${label}</td><td class="note">${now}</td><td><select aria-label="${label} style">${opts.join("")}</select></td>`;
      tr.querySelector("select").addEventListener("change", blockSummary);
      tb.appendChild(tr);
    }
    host.appendChild(det);
  }
  if (!host.children.length) host.innerHTML = `<p class="note">No block in this design comes in another style.</p>`;
  const list = document.getElementById("dlc-list");
  list.innerHTML = "";
  for (const x of b.dlcs) {
    const lab = document.createElement("label");
    const uses = x.used + x.skins_used;
    lab.title = `${x.blocks} blocks${x.skins ? `, ${x.skins} armour skins` : ""} need it` + (uses ? `; this design uses ${x.used} blocks${x.skins_used ? " and " + x.skins_used + " skinned blocks" : ""}` : "");
    lab.innerHTML = `<input type="checkbox" checked value="${x.id}"><span>${x.name}</span>${uses ? '<span class="uses">●</span>' : ""}`;
    lab.querySelector("input").addEventListener("change", blockSummary);
    list.appendChild(lab);
  }
  sel.onchange = blockSummary;
  blockSummary();
}

function blocksRequest() {
  const boxes = [...document.querySelectorAll("#dlc-list input")];
  const on = boxes.filter(b => b.checked).map(b => b.value);
  const style = { global: document.getElementById("style").value || STYLE_SOURCE };
  let n = 0;
  for (const det of document.querySelectorAll("#style-layers details[data-level]")) {
    for (const tr of det.querySelectorAll("tr[data-name]")) {
      const v = tr.querySelector("select").value;
      tr.classList.toggle("set", !!v);
      if (v) { (style[det.dataset.level] ||= {})[tr.dataset.name] = v; n++; }
    }
    const k = det.querySelectorAll("tr.set").length;
    det.querySelector("summary .note").textContent = k ? `· ${k} set` : "";
  }
  const dlcs = on.length === boxes.length ? "all" : on;
  if (dlcs === "all" && style.global === STYLE_SOURCE && !n) return null;
  return { dlcs, style };
}

function layerCount(r) {
  return r ? Object.entries(r.style).filter(([k]) => k !== "global").reduce((n, [, v]) => n + Object.keys(v).length, 0) : 0;
}

function blockSummary() {
  const boxes = [...document.querySelectorAll("#dlc-list input")];
  const off = boxes.filter(b => !b.checked).length;
  document.getElementById("dlc-count").textContent = off ? `${boxes.length - off} of ${boxes.length}` : `all ${boxes.length}`;
  const r = blocksRequest(), bits = [];
  if (r && r.style.global !== STYLE_SOURCE) bits.push(styleName(r.style.global));
  if (layerCount(r)) bits.push(layerCount(r) + " layer overrides");
  if (off) bits.push(off + " DLCs off");
  document.getElementById("block-sum").textContent = bits.length ? "· " + bits.join(", ") : "";
}

function setDlcs(ids) {                 // "all", "none" or a list of allowed ids
  for (const b of document.querySelectorAll("#dlc-list input")) b.checked = ids === "all" || (ids !== "none" && ids.includes(b.value));
  blockSummary();
}
document.getElementById("dlc-all").addEventListener("click", () => setDlcs("all"));
document.getElementById("dlc-none").addEventListener("click", () => setDlcs("none"));
document.getElementById("dlc-owned").addEventListener("click", async ev => {
  const note = document.getElementById("dlc-count");
  note.textContent = "asking Steam…";
  try {
    const r = await (await fetch("/api/dlcs-owned" + (ev.shiftKey ? "?refresh=1" : ""))).json();
    if (r.error) { note.textContent = r.error; return; }
    setDlcs(r.owned);
    note.textContent += ` · owned, checked ${r.checked.replace("T", " ")}${r.stale ? " (Steam not reachable: the last answer)" : ""}`;
  } catch (e) { note.textContent = "the owned check failed: " + e; }
});

// ---- placement rules (stages/exposure.py): access (the walk reaches it) and visibility (the fallback), in layers
const RULE_OPTIONS = {
  access: [["any", "any"], ["pathable", "prefer pathable"], ["pathable!", "must be pathable"],
    ["pathable:1/hidden", "1 pathable, rest hidden"], ["pathable:1/any", "1 pathable, rest any"],
    ["hidden", "prefer hidden"], ["hidden!", "must be hidden"]],
  visibility: [["any", "any"], ["visible", "prefer visible"], ["visible!", "must be visible"],
    ["face~visible", "prefer a whole side, a face at least"], ["face", "prefer a whole side"], ["face!", "must show a whole side"]] };
const RULE_LABEL = { access: "Reached by walking", visibility: "Seen (when not reached)" };
const RULE_LEVEL = { class: "Per class", size: "Per grid size", grid: "Per grid role", style: "Per style (any DLC, a DLC, a mod)",
  family: "Per family", purpose: "Per purpose", type: "Per block type", block: "Per block" };
let placeInfo = null;

function ruleSelect(knob, value, inherit) {
  const opts = RULE_OPTIONS[knob].slice();
  if (value && !opts.some(([v]) => v === value)) opts.push([value, value]);
  const sel = document.createElement("select");
  sel.innerHTML = (inherit ? `<option value="">(inherit)</option>` : "") +
    opts.map(([v, l]) => `<option value="${v}">${l}</option>`).join("");
  sel.value = value || "";
  sel.addEventListener("change", rulesSummary);
  return sel;
}

function fillRules(p) {
  placeInfo = p;
  for (const knob of ["access", "visibility"]) {
    const host = document.getElementById(knob + "-rules");
    host.className = "rule-layers";
    host.innerHTML = `<h3>${RULE_LABEL[knob]}</h3>`;
    const dflt = p.defaults[knob] || { global: "any" };
    const g = document.createElement("div");
    g.className = "knob";
    g.innerHTML = `<label>Global</label>`;
    const gs = ruleSelect(knob, dflt.global || "any", false);
    gs.dataset.level = "global";
    g.appendChild(gs);
    host.appendChild(g);
    for (const lv of p.levels) {
      const rows = p.layers[lv] || [];
      if (!rows.length) continue;
      const det = document.createElement("details");
      det.dataset.level = lv;
      det.innerHTML = `<summary>${RULE_LEVEL[lv] || lv} <span class="note"></span></summary><table><tbody></tbody></table>`;
      const tb = det.querySelector("tbody");
      for (const r of rows) {
        const tr = document.createElement("tr");
        tr.dataset.name = r.name;
        const label = lv === "block" ? r.name.split("/")[1] || r.name : (lv === "style" ? (p.names[r.name] || r.name) : r.name);
        tr.innerHTML = `<td title="${r.name}">${label}</td><td class="note" title="blocks · reached by walking · seen · a whole side seen">${r.n} · ${r.pathable} · ${r.visible} · ${r.face}</td><td></td>`;
        tr.children[2].appendChild(ruleSelect(knob, (dflt[lv] || {})[r.name] || "", true));
        tb.appendChild(tr);
        if ((dflt[lv] || {})[r.name]) det.open = true;
      }
      host.appendChild(det);
    }
  }
  rulesSummary();
}

// ---- ceilings (stages/space.py, zoning.ceiling): open air kept over the walk, globally and per zone
let ceilInfo = null;
function ceilSelect(value, inherit) {
  const sel = document.createElement("select");
  sel.innerHTML = (inherit ? `<option value="">(inherit)</option>` : "") + `<option value="source">as built</option>` +
    [1, 2, 3, 4, 5, 6, 8, 10].map(n => `<option value="${n}">${n} cell${n > 1 ? "s" : ""}</option>`).join("");
  sel.value = value === undefined || value === null ? "" : String(value);
  sel.addEventListener("change", ceilSummary);
  return sel;
}

function fillCeilings(c) {
  ceilInfo = c;
  const host = document.getElementById("ceiling-rules");
  host.innerHTML = "";
  const g = document.createElement("div");
  g.className = "knob";
  g.innerHTML = "<label>Global</label>";
  const gs = ceilSelect(c.default.global ?? "source", false);
  gs.dataset.level = "global";
  g.appendChild(gs);
  host.appendChild(g);
  const t = document.createElement("table");
  t.innerHTML = "<tbody></tbody>";
  for (const z of c.zones) {
    const tr = document.createElement("tr");
    tr.dataset.name = z.zone;
    const l = c.learned[z.zone];
    tr.innerHTML = `<td>${z.zone}</td><td class="note" title="rooms · tallest open air (cells) · learned from the corpus">${z.rooms} · ${z.heights.join(",")}${l ? ` · ${l[1]} (${l[0]}–${l[2]})` : ""}</td><td></td>`;
    tr.children[2].appendChild(ceilSelect((c.default.zone || {})[z.zone], true));
    t.tBodies[0].appendChild(tr);
  }
  host.appendChild(t);
  ceilSummary();
}

function ceilRequest() {
  if (!ceilInfo) return null;
  const host = document.getElementById("ceiling-rules");
  const spec = { global: host.querySelector('select[data-level="global"]').value || "source" };
  for (const tr of host.querySelectorAll("tr[data-name]")) {
    const v = tr.querySelector("select").value;
    tr.classList.toggle("set", !!v);
    if (v) (spec.zone ||= {})[tr.dataset.name] = v;
  }
  return JSON.stringify(spec) === JSON.stringify(ceilInfo.default) ? null : spec;
}

function ceilSummary() {
  document.getElementById("ceil-sum").textContent = ceilRequest() ? "· changed" : "· as built";
}

function rulesRequest() {
  if (!placeInfo) return null;
  const out = {};
  for (const knob of ["access", "visibility"]) {
    const host = document.getElementById(knob + "-rules");
    const spec = { global: host.querySelector('select[data-level="global"]').value || "any" };
    for (const det of host.querySelectorAll("details[data-level]")) {
      for (const tr of det.querySelectorAll("tr[data-name]")) {
        const v = tr.querySelector("select").value;
        tr.classList.toggle("set", !!v);
        if (v) (spec[det.dataset.level] ||= {})[tr.dataset.name] = v;
      }
      const k = det.querySelectorAll("tr.set").length;
      det.querySelector("summary .note").textContent = k ? `· ${k} set` : "";
    }
    out[knob] = spec;
  }
  const ceiling = ceilRequest();
  if (ceiling) out.ceiling = ceiling;
  return !ceiling && JSON.stringify(out) === JSON.stringify(placeInfo.defaults) ? null : out;
}

function rulesSummary() {
  const r = rulesRequest();
  document.getElementById("place-sum").textContent = r ? "· changed from the defaults" : "· the defaults";
}

function setRule(knob, lv, name, value) {                // a preset: LAYER:NAME=RULE or global=RULE
  const host = document.getElementById(knob + "-rules");
  if (lv === "global") { host.querySelector('select[data-level="global"]').value = value; return; }
  for (const tr of host.querySelectorAll(`details[data-level="${lv}"] tr[data-name]`)) {
    if (tr.dataset.name !== name) continue;
    const sel = tr.querySelector("select");
    if (![...sel.options].some(o => o.value === value)) sel.add(new Option(value, value));
    sel.value = value;
    tr.closest("details").open = true;
  }
}

// a build preset from the URL, once: &targets=cargo=x1.2,accel.back=+50%25&fidelity=1&stages=placement=0.8&seed=2
// &stretch=auto:2&build
let presetDone = false;
function presetBuild() {
  const q = new URLSearchParams(location.search);
  if (presetDone || !q.has("build")) return;
  presetDone = true;
  for (const part of (q.get("targets") || "").split(",").filter(Boolean)) {
    const [t, spec] = part.split("=", 2).length === 2 ? [part.slice(0, part.indexOf("=")), part.slice(part.indexOf("=") + 1)] : [part, ""];
    if (t.startsWith("thrusters.")) {                  // a pin: &targets=thrusters.forward.hydrogen=4
      const [, dir, type] = t.split(".");
      const i = document.querySelector(`#thrust-table tr[data-dir="${dir}"] input[data-type="${type}"]`);
      if (i) { i.value = parseInt(spec.replace(/^=/, "")) || 0; i.dispatchEvent(new Event("input")); document.getElementById("thrust-mix").open = true; }
      continue;
    }
    const tr = document.querySelector(`#targets tbody tr[data-target="${t}"]`);
    const m = spec.match(/^(x|\+|-|=)?([0-9.]+)(%)?$/);
    if (!tr || !m) continue;
    const mode = m[1] === "x" ? "x" : m[1] === "=" ? "=" : (m[1] || "=") + (m[3] ? "%" : "");
    tr.querySelector("select").value = mode;
    tr.querySelector("input").value = m[2];
    tr.querySelector("input").dispatchEvent(new Event("input"));
  }
  if (q.has("fidelity")) { fid.value = q.get("fidelity"); fidVal.value = parseFloat(fid.value).toFixed(2); }
  // &fill=forward=ion,all=hydrogen+ion (--thrust-fill) and &conveyors=never|avoid|allow (--conveyor-outside)
  for (const part of (q.get("fill") || "").split(",").filter(Boolean)) {
    const [dir, types] = part.split("=");
    for (const tr of document.querySelectorAll("#thrust-table tbody tr")) {
      if (dir === "all" || tr.dataset.dir === dir) { tr.querySelector("select").value = types; document.getElementById("thrust-mix").open = true; }
    }
    thrustSummary();
  }
  if (q.has("conveyors")) document.getElementById("conv-out").value = q.get("conveyors");
  if (q.has("machinery")) document.getElementById("mach-rooms").value = q.get("machinery") === "both" ? "" : q.get("machinery");
  // &seed=3&stretch=auto:2 (AT:CELLS[:moulded[:fit[=N]]], as the CLI's --stretch)
  if (q.has("seed")) document.getElementById("seed").value = q.get("seed");
  if (q.has("stretch")) {
    const parts = q.get("stretch").split(":");
    let fit = 0;
    while (parts.length && /^fit/.test(parts[parts.length - 1])) fit = parseInt(parts.pop().split("=")[1]) || 4;
    const moulded = parts[parts.length - 1] === "moulded";
    if (moulded) parts.pop();
    const by = document.getElementById("stretch-by");
    by.value = parts.pop() || 0;
    by.dispatchEvent(new Event("input"));
    stretchMoulded.checked = moulded;
    document.getElementById("stretch-fit").value = fit;
    document.getElementById("stretch-fit").disabled = !moulded;
    stretchWant = parts.join(":") || "auto";
    stretchAt.value = stretchWant;
    if (moulded) loadStretchCuts();
  }
  // &style=base&layers=family:thrusters=SparksOfTheFuture,grid:docked=base&dlcs=none|all|Warfare2,Contact
  if (q.has("style")) document.getElementById("style").value = q.get("style");
  for (const part of (q.get("layers") || "").split(",").filter(Boolean)) {
    const lv = part.slice(0, part.indexOf(":")), rest = part.slice(part.indexOf(":") + 1);
    const name = rest.slice(0, rest.lastIndexOf("=")), st = rest.slice(rest.lastIndexOf("=") + 1);
    for (const tr of document.querySelectorAll(`#style-layers details[data-level="${lv}"] tr[data-name]`)) {
      if (tr.dataset.name === name) { tr.querySelector("select").value = st; tr.closest("details").open = true; }
    }
  }
  if (q.has("dlcs")) setDlcs(["all", "none"].includes(q.get("dlcs")) ? q.get("dlcs") : q.get("dlcs").split(","));
  // &ceiling=global=2,hangar=4
  for (const part of (q.get("ceiling") || "").split(",").filter(Boolean)) {
    const [z, v] = part.split("=");
    const host = document.getElementById("ceiling-rules");
    if (z === "global") host.querySelector('select[data-level="global"]').value = v;
    for (const tr of host.querySelectorAll("tr[data-name]")) if (tr.dataset.name === z) tr.querySelector("select").value = v;
    document.getElementById("ceilings").open = true;
  }
  if (q.has("ceiling")) ceilSummary();
  // &access=type:Assembler=pathable:1/hidden&visibility=style:dlc=visible
  for (const knob of ["access", "visibility"]) {
    for (const part of (q.get(knob) || "").split(",").filter(Boolean)) {
      const at = part.slice(0, part.lastIndexOf("=")), v = part.slice(part.lastIndexOf("=") + 1);
      if (at === "global") setRule(knob, "global", "", v);
      else setRule(knob, at.slice(0, at.indexOf(":")), at.slice(at.indexOf(":") + 1), v);
    }
    if (q.has(knob)) { document.getElementById("place-rules").open = true; rulesSummary(); }
  }
  if (q.has("style") || q.has("layers") || q.has("dlcs")) { document.getElementById("block-prefs").open = true; blockSummary(); }
  for (const part of (q.get("stages") || "").split(",").filter(Boolean)) {
    const [s, v] = part.split("=");
    const cb = document.getElementById("sfo-" + s), rg = document.getElementById("sf-" + s);
    if (cb && rg) { cb.checked = true; cb.dispatchEvent(new Event("change")); rg.value = v; rg.dispatchEvent(new Event("input")); }
  }
  build(buildRequest());
}

function buildRequest(extraAuto = [], stageOverride = {}) {
  const targets = tgtAll();                 // every grid's (the selected grid's in the table: targets by grid)
  const stages = sfRequest();               // (per-grid fidelity: "grid:G" and "grid:G:STAGE" beside the stages)
  Object.assign(stages, stageOverride);
  const thr = thrustRequest(), conv = document.getElementById("conv-out").value;
  const mach = document.getElementById("mach-rooms").value;
  Object.assign(targets, thr.targets);
  return { src: designSrc, chain: { id: null, parent: 0, source: designSrc },
    fidelity: parseFloat(document.getElementById("fid").value), stages, targets,
    symmetric: document.getElementById("sym").checked, check: document.getElementById("chk").checked,
    auto: [...new Set([...extraAuto, ...thr.auto, ...(conv ? ["conveyors:" + conv] : []),
      ...(mach ? ["machinery:" + mach] : []), ...layoutRequest(), ...ventsRequest(), ...hostsRequest(), ...symRequest(), ...sunRequest(),
      ...shipsRequest(), ...compAll(),
      ...(parseInt(document.getElementById("sun-wings").value) > 0 ? ["sunwings:" + parseInt(document.getElementById("sun-wings").value)] : [])])],
    blocks: blocksRequest(),
    placement: rulesRequest(),
    seed: Math.max(1, parseInt(document.getElementById("seed").value) || 1), stretch: stretchRequest(),
    trace: parseInt(document.getElementById("trace-level").value) || 1,
    grow: fixGrow };
}

// compartments grown by warnings' fixes (there's no grow panel yet: the Add zone popup is to come); kept for the
// next builds of this design until removed
let fixGrow = null;                       // [grow spec ...] or null
function showGrow() {
  const n = document.getElementById("grow-note");
  n.hidden = !(fixGrow && fixGrow.length);
  if (!n.hidden) n.querySelector("span").textContent = "Grows " + fixGrow.map(g =>
    `${/^[aeiou]/.test(g.zone || "") ? "an" : "a"} ${g.zone || "spare"} compartment (${g.how === "hull" ? "cut through the hull wall" : g.floor + " cells of floor, bolted on"}${g.tank ? ", its own oxygen tank" : ""}${g.automation && g.automation !== "none" ? ", automated" : ""})`).join(", then ") + ".";
}
document.getElementById("grow-remove").addEventListener("click", () => { fixGrow = null; showGrow(); });

// the new section's zones (a moulded stretch): checkboxes, the zones furnishing knows
const STRETCH_ZONES = ["galley", "farm", "quarters", "bathroom", "medbay", "office", "lounge", "lab", "armory", "bridge",
  "production", "cargo hold", "engineering", "spare"];
(function () {
  const host = document.getElementById("stretch-zones");
  for (const z of STRETCH_ZONES) {
    const l = document.createElement("label");
    l.style.cssText = "display:flex;gap:3px;align-items:center;font-size:12px";
    l.innerHTML = `<input type="checkbox" value="${z}">${z}`;
    host.appendChild(l);
  }
})();
// mirroring by kind (adjust.SYM_GROUPS): auto entries "sym:<group>=mirror|none"; "" follows the default
const SYM_KINDS = [["rooms", "Furnishings in rooms", "none"], ["sun", "Sun blocks", ""], ["thrust", "Thrusters", ""],
  ["machinery", "Machinery", ""], ["mounts", "Turrets and guns", ""]];
(function () {
  const host = document.getElementById("sym-list");
  for (const [g, label, def] of SYM_KINDS) {
    const row = document.createElement("div");
    row.className = "knob";
    row.innerHTML = `<label for="sym-${g}">${label}</label><select id="sym-${g}" data-def="${def}">
      <option value="">${def === "none" ? "one-sided (default)" : "as the master (default)"}</option>
      <option value="mirror">mirrored</option><option value="none">one-sided</option></select>`;
    row.querySelector("select").addEventListener("change", symSummary);
    host.appendChild(row);
  }
})();
function symRequest() {
  return SYM_KINDS.map(([g]) => [g, document.getElementById("sym-" + g).value]).filter(([, v]) => v).map(([g, v]) => `sym:${g}=${v}`);
}
function symSummary() {
  const set = symRequest();
  document.getElementById("sym-sum").textContent = set.length ? set.map(x => x.slice(4).replace("=", ": ")).join(", ") : "";
}

// sun decks: where each kind may be added ("sunsurf:<kind>=a+b"), and the wings' ends ("sunends:<mode>")
const SUN_KINDS = [["solar", "Solar panels"], ["algae", "Algae farms"], ["oxygen", "Oxygen farms"]];
const SURFS = ["top", "bottom", "sides", "ends"];
(function () {
  const tb = document.querySelector("#sun-surf tbody");
  for (const [k, label] of SUN_KINDS) {
    const tr = document.createElement("tr");
    tr.dataset.kind = k;
    tr.innerHTML = `<td>${label}</td>` + SURFS.map(s => `<td><input type="checkbox" value="${s}" aria-label="${label} on the ${s}"></td>`).join("");
    for (const i of tr.querySelectorAll("input")) i.addEventListener("change", sunSummary);
    tb.appendChild(tr);
  }
  document.getElementById("sun-ends").addEventListener("change", sunSummary);
})();
function sunZoneList(d) {
  const host = document.getElementById("sun-zone-list");
  host.innerHTML = "";
  for (const z of d.sun_zones || []) {
    const row = document.createElement("div");
    row.className = "knob";
    row.innerHTML = `<label for="sz-${z.name}">${z.name} <span class="note">(${z.count})</span></label>
      <input type="number" id="sz-${z.name}" data-zone="${z.name}" min="0" step="0.5" placeholder="1" style="width:56px">`;
    row.querySelector("input").addEventListener("input", sunSummary);
    host.appendChild(row);
  }
  if (!(d.sun_zones || []).length) host.innerHTML = '<p class="note">This design has no sun blocks of its own.</p>';
}
function sunRequest() {
  const out = [];
  for (const i of document.querySelectorAll("#sun-zone-list input")) if (i.value !== "") out.push(`sunzone:${i.dataset.zone}=${i.value}`);
  for (const tr of document.querySelectorAll("#sun-surf tbody tr")) {
    const on = [...tr.querySelectorAll("input:checked")].map(i => i.value);
    if (on.length) out.push(`sunsurf:${tr.dataset.kind}=${on.join("+")}`);
  }
  const e = document.getElementById("sun-ends").value;
  if (e) out.push("sunends:" + e);
  return out;
}
function sunSummary() {
  document.getElementById("sun-sum").textContent = sunRequest().map(x => x.replace(/^sun(surf|ends):/, "")).join(", ");
}

function ventsRequest() {                  // ["vents:every" | "vents:min=N" | ..., "airlock-vents:each" | ...]: adjust.vent_policy
  const r = document.getElementById("vents-rooms").value, l = document.getElementById("vents-airlocks").value;
  const n = Math.max(1, parseInt(document.getElementById("vents-min").value) || 8);
  return [...(r ? ["vents:" + (r === "min" ? "min=" + n : r)] : []), ...(l ? ["airlock-vents:" + l] : []),
    ...(document.getElementById("vents-join").value ? ["conveyor-networks:join"] : [])];
}
function stretchZones() { return [...document.querySelectorAll("#stretch-zones input:checked")].map(i => i.value); }
function setStretchZone(z, on = true) {
  const i = document.querySelector(`#stretch-zones input[value="${z}"]`);
  if (i) i.checked = on;
}

// a placement warning's fixes applied: the request patched (stretch and targets merged), the panel's knobs set
// to match (so the next Generate keeps them), and built again
function applyFixes(req, fixes) {
  const next = JSON.parse(JSON.stringify(req));
  for (const { patch } of fixes) {
    if (patch.stretch) {
      next.stretch = Object.assign({ at: "auto", by: 1 }, next.stretch || {}, patch.stretch);
      const by = document.getElementById("stretch-by");
      by.value = next.stretch.by;
      by.dispatchEvent(new Event("input"));
      if (stretchMoulded.checked !== !!next.stretch.moulded) {
        stretchMoulded.checked = !!next.stretch.moulded;
        stretchMoulded.dispatchEvent(new Event("change"));
      }
      document.getElementById("stretch-fit").value = next.stretch.fit || 0;
    }
    if (patch.targets) {                      // (a fix's targets are the main grid's)
      next.targets = Object.assign({}, next.targets || {}, patch.targets);
      tgtSave();
      for (const [t, spec] of Object.entries(patch.targets)) if (/^=([0-9.]+)$/.test(spec)) gridTargets[""][t] = spec;
      if (tgtGrid === "") tgtFill();
    }
    if (patch.bay || patch.bay_set) {                // the machinery bay grows by the fix's cells (bay_set: set to)
      const b = document.getElementById("bay-by");
      b.value = patch.bay_set ? patch.bay : (parseInt(b.value) || 0) + patch.bay;
      next.stretch = Object.assign({ at: "auto", by: 0 }, next.stretch || {}, { bay: parseInt(b.value) });
      if (!next.stretch.by && !next.stretch.bay) next.stretch = null;
    }
    if (patch.stages) {
      next.stages = Object.assign({}, next.stages || {}, patch.stages);
      for (const [st, v] of Object.entries(patch.stages)) {
        const cb = document.getElementById("sfo-" + st), rg = document.getElementById("sf-" + st);
        if (cb && rg) { cb.checked = true; cb.dispatchEvent(new Event("change")); rg.value = v; rg.dispatchEvent(new Event("input")); }
      }
    }
    if (patch.sun_wings) {
      document.getElementById("sun-wings").value = patch.sun_wings;
      next.auto = [...(next.auto || []).filter(x => !x.startsWith("sunwings:")), "sunwings:" + patch.sun_wings];
    }
    if (patch.machinery_rooms) {
      next.auto = [...(next.auto || []).filter(x => !x.startsWith("machinery:")), "machinery:" + patch.machinery_rooms];
      document.getElementById("mach-rooms").value = patch.machinery_rooms === "both" ? "" : patch.machinery_rooms;
    }
    if (patch.layout_allow) {                       // a layout knob: kept for this design, and asked of the build
      next.auto = [...new Set([...(next.auto || []), "layout:" + patch.layout_allow])];
      try {
        const all = JSON.parse(localStorage.getItem("se-gen-layout-allow") || "{}");
        all[designSrc] = [...new Set([...(all[designSrc] || []), patch.layout_allow])];
        localStorage.setItem("se-gen-layout-allow", JSON.stringify(all));
      } catch (e) { /* not kept */ }
    }
    if (patch.bank) {                               // a thruster bank's setting (--bank DIR:FIELD=VALUE), merged
      next.auto = [...(next.auto || []), "bank:" + patch.bank];
    }
    if (patch.conveyor_outside) {
      next.auto = [...(next.auto || []).filter(x => !x.startsWith("conveyors:")), "conveyors:" + patch.conveyor_outside];
      document.getElementById("conv-out").value = patch.conveyor_outside;
    }
    if ("symmetric" in patch) {
      next.symmetric = patch.symmetric;
      document.getElementById("sym").checked = patch.symmetric;
    }
    if (patch.drop_grow !== undefined) {           // a compartment that can't be grown: left out
      const keep = g => (g.zone || null) !== (patch.drop_grow || null);
      fixGrow = (fixGrow || []).filter(keep);
      next.grow = (Array.isArray(next.grow) ? next.grow : next.grow ? [next.grow] : []).filter(keep);
      if (!next.grow.length) next.grow = null;
      if (!fixGrow.length) fixGrow = null;
      showGrow();
    }
    if (patch.stretch_floor) {
      document.getElementById("stretch-floor").value = patch.stretch_floor === "fill" ? "" : patch.stretch_floor;
      next.stretch = stretchRequest();
    }
    if (patch.stretch_zone) {                       // the new section zoned: a moulded stretch (4 cells unless set)
      const by = document.getElementById("stretch-by");
      if (!(parseInt(by.value) > 0)) { by.value = 4; by.dispatchEvent(new Event("input")); }
      if (!stretchMoulded.checked) { stretchMoulded.checked = true; stretchMoulded.dispatchEvent(new Event("change")); }
      setStretchZone(patch.stretch_zone);
      next.stretch = stretchRequest();
    }
    if (patch.grow) {                               // several compartments: one after another in one build
      const list = Array.isArray(next.grow) ? next.grow : next.grow ? [next.grow] : [];
      const at = list.findIndex(g => (g.zone || null) === (patch.grow.zone || null));
      if (at < 0) list.push(patch.grow);
      else if (patch.grow.tank) list[at] = Object.assign({}, list[at], patch.grow);   // the same airlock, reshaped for its tank
      next.grow = fixGrow = list;
      showGrow();
    }
  }
  build(next);
}

// thrusters by type and direction: a typed count pins it (targets thrusters.<dir>.<type>); the fill picks the types
// an acceleration target scales (auto entries "fill:<dir>=<types>")
const THRUST_TYPES = ["ion", "hydrogen", "atmospheric"];
const FILLS = [["", "auto"], ["ion", "ion"], ["hydrogen", "hydrogen"], ["atmospheric", "atmo"], ["ion+hydrogen", "ion, then H2"],
  ["hydrogen+ion", "H2, then ion"]];
function thrustTable(counts) {
  const tb = document.querySelector("#thrust-table tbody");
  tb.innerHTML = "";
  for (const [dir, by] of Object.entries(counts)) {
    const tr = document.createElement("tr");
    tr.dataset.dir = dir;
    tr.innerHTML = `<td>${dir}</td>` + THRUST_TYPES.map(t => `<td><input type="number" min="0" step="1" data-type="${t}"
      placeholder="${by[t] || 0}" aria-label="${dir} ${t} thrusters (pin)" title="now ${by[t] || 0}; type a number to pin it"></td>`).join("") +
      `<td><select aria-label="${dir} fill">${FILLS.map(([v, l]) => `<option value="${v}">${l}</option>`).join("")}</select></td>`;
    for (const i of tr.querySelectorAll("input")) i.addEventListener("input", () => { i.classList.toggle("pinned", i.value !== ""); thrustSummary(); });
    tr.querySelector("select").addEventListener("change", thrustSummary);
    tb.appendChild(tr);
  }
  thrustSummary();
}
function layoutRequest() {                 // ["layout:sort", "layout:<kind>=<deck|any>", ...] when Auto-sort layout is on
  if (!document.getElementById("layout-sort").checked) return [];
  let all = {};
  try { all = JSON.parse(localStorage.getItem("se-gen-layout-allow") || "{}"); } catch (e) { all = {}; }
  const knobs = new Set();                   // the knobs set in build mode for this design, or for the ship edited from it
  for (const [k, v] of Object.entries(all)) if (k === designSrc || k === currentSrc || k === (typeof bm !== "undefined" && bm.base)) for (const x of v) knobs.add(x);
  return ["layout:sort", ...[...knobs].map(x => "layout:" + x)];
}
function thrustRequest() {                 // {targets: {thrusters.<dir>.<type>: "=N"}, auto: ["fill:<dir>=<types>"]}
  const targets = {}, auto = [];
  for (const tr of document.querySelectorAll("#thrust-table tbody tr")) {
    for (const i of tr.querySelectorAll("input")) if (i.value !== "") targets[`thrusters.${tr.dataset.dir}.${i.dataset.type}`] = "=" + Math.max(0, parseInt(i.value) || 0);
    const f = tr.querySelector("select").value;
    if (f) auto.push(`fill:${tr.dataset.dir}=${f}`);
  }
  return { targets, auto };
}
function thrustSummary() {
  const r = thrustRequest(), n = Object.keys(r.targets).length + r.auto.length;
  document.getElementById("thrust-sum").textContent = n ? `${Object.keys(r.targets).length} pinned, ${r.auto.length} fills set` : "";
}

// per-stage fidelity help (hover): what each stage covers, and what a fidelity value's tier lets it change
const STAGE_HELP = {
  envelope: "The hull's volume and cross-section: the shape everything else sits in.",
  zoning: "Rooms, the walkway, doors and airlocks, and which use each room is (galley, quarters, engineering ...). " +
    "Furnishings (kitchens, farm plots, beds ...) answer to it: from the swap tier they may take room floor and open " +
    "unused enclosed space into a room.",
  placement: "Functional blocks: machinery, power, cargo, tanks, thrusters, turrets. Adjustments (targets) answer to it: " +
    "from the swap tier a thruster may take hull plating's place in the wall; from shift, blocks move within their " +
    "use; from re-place they're placed anew by the placement rules learned from the corpus.",
  networks: "Conveyors and sorters. Kept pieces stay; from the swap tier a route may swap hull plating for an " +
    "armoured duct, and blocks that moved are rerouted.",
  skin: "The armour shell: cubes, slopes, corners and plating. Below 1.00 it's fitted again over the hull in the " +
    "design's own armour poses.",
  finish: "Windows, lights, decor and paint.",
  modules: "Sub-grids on joints: rotors, hinges, pistons, and what they carry (turrets, tool rigs, doors).",
  docked: "Craft docked by connector or merge block: separate ships riding along.",
};
const TIER_HELP = {
  "keep": "blocks stay as they are; adjustments only add or remove",
  "swap": "a block may be replaced where it stands (another style, hull plating for a duct or a thruster)",
  "shift": "blocks may move within their use",
  "re-place": "blocks are placed anew by the learned rules",
  "style only": "only the style is kept (the systems stage would choose what goes where: not built yet)",
};
const REGENERATES = new Set(["skin", "placement", "networks"]);    // the stages that can regenerate today
function tierOf(v, d) {
  for (const [lim, name] of (d.tiers || [])) if (v >= lim) return name;
  return "style only";
}
function stageHelp(stage, d) {
  const rel = (d.release || {})[stage];
  const tiers = (d.tiers || []).map(([lim, name]) => `  ${lim.toFixed(2)}+  ${name}: ${TIER_HELP[name] || ""}`).join("\n");
  const release = rel === undefined ? "" : (REGENERATES.has(stage) ? `Below ${rel.toFixed(2)} the stage regenerates its blocks.`
    : `Below ${rel.toFixed(2)} it would regenerate, which isn't built yet: the master fidelity keeps it; set here, ` +
      "the build stops and says so.") + "\n\n";
  return `${STAGE_HELP[stage] || stage}\n\n${release}Tiers (from the value down):\n${tiers}\n\n` +
    "Tick the box to override the master fidelity for this stage.";
}
function tierHelp(v, stage, d) {
  const name = tierOf(v, d), rel = (d.release || {})[stage];
  return `${v.toFixed(2)}: ${name}: ${TIER_HELP[name] || ""}` +
    (rel !== undefined && v < rel ? (REGENERATES.has(stage) ? "; the stage regenerates" : "; regenerating isn't built yet") : "");
}

// the machinery bay: whether this design has a slice to grow (stretch.cuts, purpose bay); without one the knob is off
async function loadBayCuts() {
  const src = designSrc, inp = document.getElementById("bay-by"), note = document.getElementById("bay-note");
  inp.disabled = true;
  note.hidden = false;
  note.textContent = "Machinery bay: finding a slice of machinery to grow ...";
  let r;
  try { r = await (await fetch(`/api/stretch-cuts?src=${encodeURIComponent(src)}&moulded=1&purpose=bay`)).json(); }
  catch (e) { r = { error: String(e) }; }
  if (src !== designSrc) return;
  if (r.cuts && r.cuts.length) {
    inp.disabled = false;
    const best = r.cuts.find(c => c.station === r.best);
    note.textContent = `Machinery bay: grows at station ${r.best} (${Math.round(100 * best.fraction)} % from the bow), ` +
      `about ${best.bay} cells of dead space a cell.`;
  } else {
    inp.value = 0;
    note.textContent = r.error ? "Machinery bay: couldn't look for a slice: " + r.error :
      "Machinery bay: off for this design: no slice of its hull holds machinery in enclosed dead space (its machinery " +
      "stands beside the rooms). Machinery goes in rooms instead: Machinery in rooms and its host rooms below.";
  }
}

// machinery host rooms: the design's room labels, ticked where the default hosts match (adjust.MACHINE_HOSTS)
function hostList(d) {
  const host = document.getElementById("mach-host-list");
  host.innerHTML = "";
  const def = d.machine_hosts || [];
  for (const lab of d.room_labels || []) {
    const id = "mh-" + lab.replace(/\W+/g, "-");
    const row = document.createElement("div");
    row.className = "knob";
    row.innerHTML = `<label for="${id}">${lab}</label><input type="checkbox" id="${id}" value="${lab}">`;
    const cb = row.querySelector("input");
    cb.checked = def.some(h => lab.includes(h));
    cb.dataset.def = cb.checked ? "1" : "";
    cb.addEventListener("change", hostSummary);
    host.appendChild(row);
  }
  hostSummary();
}
function hostsRequest() {                  // ["machinery-hosts:a+b"] when the ticks differ from the defaults, else []
  const boxes = [...document.querySelectorAll("#mach-host-list input")];
  if (boxes.every(b => b.checked === !!b.dataset.def)) return [];
  return ["machinery-hosts:" + boxes.filter(b => b.checked).map(b => b.value).join("+")];
}
function hostSummary() {
  const on = [...document.querySelectorAll("#mach-host-list input")].filter(b => b.checked).map(b => b.value);
  document.getElementById("mach-hosts-sum").textContent = on.length ? on.join(", ") : "none";
}

function stretchRequest() {               // {at, by, moulded, fit, bay}, or null when neither stretch is set
  const by = Math.max(0, parseInt(document.getElementById("stretch-by").value) || 0);
  const bay = Math.max(0, parseInt(document.getElementById("bay-by").value) || 0);
  if (by <= 0 && bay <= 0) return null;
  const moulded = document.getElementById("stretch-moulded").checked;
  const zone = moulded ? stretchZones() : [];
  const floor = moulded ? document.getElementById("stretch-floor").value : "";
  const runs = moulded ? document.getElementById("stretch-runs").value : "";
  // enclosed: beside the walk (side rooms, walls "side", the default) or across the section (bulkheads)
  const rooms = moulded && zone.length ? document.getElementById("stretch-rooms").value : "";
  const axis = document.getElementById("stretch-axis").value, mirror = document.getElementById("stretch-mirror").value;
  return Object.assign({ at: document.getElementById("stretch-at").value || "auto", by, moulded, bay,
    fit: moulded ? Math.max(0, parseInt(document.getElementById("stretch-fit").value) || 0) : 0 }, zone.length ? { zone } : {},
    floor ? { floor } : {}, rooms ? { rooms: "enclosed" } : {}, rooms === "across" ? { walls: "across" } : {},
    runs ? { runs } : {}, axis ? { axis } : {}, axis && mirror ? { mirror } : {});
}

// the way the hull grows: another axis lists that axis's stations
document.getElementById("stretch-axis").addEventListener("change", () => { stretchAt.value = "auto"; loadStretchCuts(); });
// the stretch's cut: this design's stations (stretch.cuts), auto first; moulded changes which cuts are open
const stretchAt = document.getElementById("stretch-at"), stretchMoulded = document.getElementById("stretch-moulded");
let stretchWant = null;                                // a station the URL asked for, kept until the list arrives
async function loadStretchCuts() {
  const src = designSrc;
  if (!src) return;
  const keep = stretchWant || stretchAt.value, note = document.getElementById("stretch-note");
  stretchAt.disabled = true;
  stretchAt.innerHTML = '<option value="auto">auto (finding the cuts ...)</option>';
  let r;
  try {
    const ax = document.getElementById("stretch-axis").value;
    r = await (await fetch(`/api/stretch-cuts?src=${encodeURIComponent(src)}&moulded=${stretchMoulded.checked ? 1 : 0}` +
      (ax ? `&axis=${encodeURIComponent(ax)}` : ""))).json();
  } catch (e) { r = { error: String(e) }; }
  if (src !== designSrc) return;                       // another design was loaded meanwhile
  stretchAt.disabled = false;
  stretchAt.innerHTML = "";
  const opt = (value, text, title) => {
    const o = document.createElement("option");
    o.value = value; o.textContent = text; if (title) o.title = title;
    stretchAt.appendChild(o);
  };
  if (r.error || !r.cuts || !r.cuts.length) {
    opt("auto", "auto");
    note.textContent = r.error ? "Couldn't list the cuts: " + r.error : "This design has no slice with room air to stretch.";
    return;
  }
  const pct = f => Math.round(100 * f) + " %";
  const best = r.cuts.find(c => c.station === r.best);
  opt("auto", `auto (station ${r.best}, ${pct(best.fraction)})`);
  opt("bay", "bay: the best cut through machinery", "Cut through the machinery: the copy leaves enclosed dead space for batteries, tanks and reactors");
  for (const c of r.cuts) {
    opt(String(c.station), `station ${c.station} (${pct(c.fraction)})${c.strict ? "" : " relaxed"}`,
      `${pct(c.fraction)} of the length from the bow; ${c.room} room cells in the slice. ` + (c.strict ?
        "A clean cut: everything in the slice repeats" : "A relaxed cut, checked after building: " + c.issues.join("; ")));
  }
  stretchAt.value = [...stretchAt.options].some(o => o.value === String(keep)) ? String(keep) : "auto";
  stretchWant = null;
  note.textContent = `${r.cuts.length} stations can be cut (every slice with room air${stretchMoulded.checked ?
    ", none straddled by a block" : ""}); the % is from the bow. "Relaxed" ones hold something that doesn't repeat: ` +
    "hover an option for what. A station the build can't keep whole falls back to the nearest that can.";
}
stretchMoulded.addEventListener("change", () => {
  document.getElementById("stretch-fit").disabled = !stretchMoulded.checked;
  loadStretchCuts();
});
document.getElementById("stretch-by").addEventListener("input", e => {
  document.getElementById("stretch-more").hidden = !(parseInt(e.target.value) > 0);
});

const OPTION_TEXT = { most: "Take what fits", asymmetric: "Allow unpaired blocks", ion: "Ion thrusters instead of hydrogen" };

// ---- the generation message (a pause, can't build, an error): a panel over the render, moved by its header and
// resized from its corner (longer text scrolls inside). Dropped partly off the render, it snaps to the edge; it
// keeps its place and size (this page's storage) when the message changes or comes back, and hides once cleared.
const msgEl = document.getElementById("gen-msg"), msgHead = document.getElementById("gen-msg-head");
const MSG_KEY = "se-generator.gen-msg";
let msgPlace = null;
try { msgPlace = JSON.parse(localStorage.getItem(MSG_KEY) || "null"); } catch (e) { msgPlace = null; }

function saveMsgPlace() {
  if (msgEl.hidden) return;
  msgPlace = { left: msgEl.offsetLeft, top: msgEl.offsetTop, width: msgEl.offsetWidth, height: msgEl.offsetHeight };
  try { localStorage.setItem(MSG_KEY, JSON.stringify(msgPlace)); } catch (e) { /* storage off: this page load keeps it */ }
}

function snapMsg(sizing = false) {        // inside the render: any part off it snaps back to the edge
  if (msgEl.hidden) return;
  const host = msgEl.parentElement, W = host.clientWidth, H = host.clientHeight;
  if (sizing) {                           // a resize stops at the edge: the size gives way, the place stays
    const left = Math.max(0, msgEl.offsetLeft), top = Math.max(0, msgEl.offsetTop);
    if (left + msgEl.offsetWidth > W) msgEl.style.width = Math.max(W - left, 0) + "px";
    if (top + msgEl.offsetHeight > H) msgEl.style.height = Math.max(H - top, 0) + "px";
    return;
  }
  const w = Math.min(msgEl.offsetWidth, W), h = Math.min(msgEl.offsetHeight, H);
  if (w !== msgEl.offsetWidth) msgEl.style.width = w + "px";
  if (h !== msgEl.offsetHeight) msgEl.style.height = h + "px";
  msgEl.style.left = Math.min(Math.max(0, msgEl.offsetLeft), W - w) + "px";
  msgEl.style.top = Math.min(Math.max(0, msgEl.offsetTop), H - h) + "px";
}

function showMsg(kind, title) {           // the message's body, emptied, for the caller to fill
  const body = document.getElementById("gen-msg-body");
  body.innerHTML = "";
  body.scrollTop = 0;
  msgEl.className = kind;
  document.getElementById("gen-msg-title").textContent = title;
  if (msgEl.hidden && msgPlace) {
    for (const k of ["left", "top", "width", "height"]) msgEl.style[k] = msgPlace[k] + "px";
  }
  msgEl.hidden = false;
  requestAnimationFrame(() => { snapMsg(); saveMsgPlace(); });
  return body;
}

function clearMsg() { msgEl.hidden = true; }
// closed by its ×: the next generation's message opens it again (showMsg)
document.getElementById("gen-msg-close").addEventListener("click", () => { saveMsgPlace(); clearMsg(); });

let msgDrag = null;
msgHead.addEventListener("pointerdown", e => {
  if (e.button !== 0 || e.target.closest("button")) return;     // the close button isn't a drag handle
  msgDrag = { x: e.clientX - msgEl.offsetLeft, y: e.clientY - msgEl.offsetTop };
  msgHead.setPointerCapture(e.pointerId);
  e.preventDefault();
});
msgHead.addEventListener("pointermove", e => {
  if (!msgDrag) return;
  msgEl.style.left = (e.clientX - msgDrag.x) + "px";
  msgEl.style.top = (e.clientY - msgDrag.y) + "px";
});
for (const ev of ["pointerup", "pointercancel"]) {
  msgHead.addEventListener(ev, () => { if (!msgDrag) return; msgDrag = null; snapMsg(); saveMsgPlace(); });
}
new ResizeObserver(() => { if (!msgEl.hidden && !msgDrag) { snapMsg(true); saveMsgPlace(); } }).observe(msgEl);
window.addEventListener("resize", () => { snapMsg(); saveMsgPlace(); });

async function build(req) {
  if (!designSrc) return;
  saveSession();
  setTimeout(recents, 1500);                         // the server lists the build once it's done (and again below)
  const st = document.getElementById("build-status"), out = document.getElementById("build-result");
  if (shareBusy()) { st.textContent = "a build is running (started from " + (share.busy.from || "elsewhere") + "): wait for it"; return; }
  building = true; busyUI();
  st.textContent = "Generating ...";
  out.innerHTML = "";
  try {
    const r = await (await fetch("/api/build", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req) })).json();
    if (r.busy) { st.textContent = r.message; return; }      // another build is running: nothing started
    if (!reportBuild(req, r)) { sharePublish("result", { n: Date.now(), req, r }); return; }
    buildSrc = r.scene_src;
    if (live.on) {                                   // the ship on screen is this one now
      const panel = buildRequest();
      if (req.live) {                                // a step: what it replaced is kept for Undo step
        live.history.push({ cur: live.cur, steps: live.steps, anchor: live.anchor, panel: live.panel });
        if (live.history.length > 30) live.history.shift();
        live.steps += 1;
      }
      live.cur = buildSrc;
      if (!req.live) { live.anchor = live.cur; live.steps = 0; live.history = []; }
      live.panel = panel;
      liveUI();
    }
    recents();
    try {                                            // the session remembers the ship it built too
      const ses = JSON.parse(localStorage.getItem(SESSION_KEY) || "null");
      if (ses && ses.src === designSrc) localStorage.setItem(SESSION_KEY, JSON.stringify(Object.assign(ses, { bp: r.bp })));
    } catch (e) { /* storage off */ }
    buildCount += 1;                                  // the generated ship's analysis is new
    document.getElementById("view-switch").hidden = false;
    if (r.chain) {                                    // a generation of a chain: shown, the panel on its parent
      chain = r.chain;
      saveSession();
      await selectGen(chain.gens.length, req);
    } else await showBuild(true);
    sharePublish("result", { n: Date.now(), req, r });
  } catch (e) {
    st.textContent = "failed";
    const pre = document.createElement("pre");
    pre.textContent = e.message;
    showMsg("error", "Generation failed").appendChild(pre);
  } finally {
    building = false; busyUI();
  }
}
var building = false;                         // this page's build is running
function busyUI() {                          // no second build while one runs (here, or anywhere on a shared instance)
  const on = building || shareBusy();
  document.getElementById("build").disabled = on;
  document.getElementById("build-this").disabled = on || shownGen === 0;
}

// A build's outcome in the page: the message (why it can't, what's unmet, the placement warnings, each with its fixes)
// and, built, the targets, checks and log under the panel. Returns whether it built.
function reportBuild(req, r) {
  const st = document.getElementById("build-status"), out = document.getElementById("build-result");
  out.innerHTML = "";
  {
    if (r.status === "error" || r.status === "cant") {
      st.textContent = r.status === "cant" ? "can't generate" : "error";
      const body = showMsg(r.status, r.status === "cant" ? "Can't generate with these settings" : "Generation error");
      const pre = document.createElement("pre");
      pre.textContent = r.message;
      body.appendChild(pre);
      for (const f of r.fixes || []) {                // what would let it build
        const b = document.createElement("button");
        if (f.recommended) b.className = "primary";
        b.textContent = (f.recommended ? "★ Recommended: " : "Apply: ") + f.label;
        b.title = "The same from the command line: " + f.cli;
        b.addEventListener("click", () => applyFixes(req, [f]));
        body.appendChild(b);
      }
      if (!(r.fixes || []).length) body.appendChild(Object.assign(document.createElement("p"), { className: "note",
        textContent: "No automatic fix is known for this; the message says what blocked it." }));
      return false;
    }
    if (r.status === "paused") {
      st.textContent = "paused (see the message)";
      const box = showMsg("paused", "Generation paused: what's unmet, and what you can do");
      const pre = document.createElement("pre");
      pre.textContent = r.report.join("\n");
      box.appendChild(pre);
      for (const f of r.fixes || []) {               // structured fixes (the machinery bay ...)
        const b = document.createElement("button");
        if (f.recommended) b.className = "primary";
        b.textContent = (f.recommended ? "★ Recommended: " : "Apply: ") + f.label;
        b.title = "The same from the command line: " + f.cli;
        b.addEventListener("click", () => applyFixes(req, [f]));
        box.appendChild(b);
      }
      for (const o of r.options) {
        const b = document.createElement("button");
        b.textContent = "Apply: " + (OPTION_TEXT[o] || o);
        b.addEventListener("click", () => build(Object.assign({}, req, { auto: [...(req.auto || []), o] })));
        box.appendChild(b);
      }
      // the report's suggested stage fidelities (e.g. --stage placement=0.8), as one one-click adjustment
      const sug = Object.assign({}, r.stages_suggested || {});
      for (const m of r.report.join("\n").matchAll(/--stage (\w+)=([0-9.]+)/g)) sug[m[1]] = parseFloat(m[2]);
      if (Object.keys(sug).length) {
        const b = document.createElement("button");
        b.textContent = "Apply: " + Object.entries(sug).map(([st, v]) => `${st} fidelity ${v}`).join(", ");
        b.addEventListener("click", () => {
          for (const [st, v] of Object.entries(sug)) {
            const cb = document.getElementById("sfo-" + st), rg = document.getElementById("sf-" + st);
            if (cb && rg) { cb.checked = true; cb.dispatchEvent(new Event("change")); rg.value = v; rg.dispatchEvent(new Event("input")); }
          }
          build(Object.assign({}, req, { stages: Object.assign({}, req.stages, sug) }));
        });
        box.appendChild(b);
      }
      // DLCs the filter excluded that the build needs: allow them
      if ((r.allow || []).length) {
        const names = r.allow.map(id => (designInfo.blocks.dlcs.find(x => x.id === id) || { name: id }).name);
        const b = document.createElement("button");
        b.textContent = "Allow: " + names.join(", ");
        b.addEventListener("click", () => {
          for (const box of document.querySelectorAll("#dlc-list input")) if (r.allow.includes(box.value)) box.checked = true;
          blockSummary();
          build(Object.assign({}, req, { blocks: blocksRequest() }));
        });
        box.appendChild(b);
      }
      return false;
    }
    // built: placement warnings (pieces off their preferred place, with the knobs that would allow it) open the
    // message too, each with its fixes as buttons (the recommended one starred); a clean build clears it
    const warned = r.warnings || [];
    if (warned.length) {
      const box = showMsg("warning", `Generated with ${warned.length} placement warning${warned.length > 1 ? "s" : ""}`);
      // the recommended fixes together, each once (zones and compartments add up: one build)
      const recs = [], seen = new Set();
      for (const f of warned.flatMap(w => w.fixes.filter(f => f.recommended))) {
        const k = JSON.stringify(f.patch);
        if (seen.has(k)) continue;
        seen.add(k);
        recs.push(f);
      }
      if (recs.length > 1) {
        const b = document.createElement("button");
        b.className = "primary";
        b.textContent = `Apply all recommended (${recs.length})`;
        b.title = recs.map(f => f.label).join("\n");
        b.addEventListener("click", () => applyFixes(req, recs));
        box.appendChild(b);
      }
      for (const w of warned) {
        const pre = document.createElement("pre");
        pre.textContent = w.text;
        box.appendChild(pre);
        for (const f of w.fixes) {
          const b = document.createElement("button");
          if (f.recommended) b.className = "primary";
          b.textContent = (f.recommended ? "★ Recommended: " : "Apply: ") + f.label;
          b.title = "The same from the command line: " + f.cli;
          b.addEventListener("click", () => applyFixes(req, [f]));
          box.appendChild(b);
        }
      }
    } else clearMsg();
    st.textContent = `generated in ${r.seconds} s`;
    let html = "";
    if (r.targets) {
      html += "<table><tr><th>Target</th><th>Source</th><th>Wanted</th><th>Built</th></tr>";
      for (const t of r.targets) {
        const unit = (designInfo.rows.find(x => x.target === t.target) || {}).unit ?? "";
        const ok = Math.abs(t.built - t.wanted) <= 0.02 * Math.abs(t.wanted) + 1e-9;
        html += `<tr><td>${LABELS[t.target] || t.target}</td><td>${fmt(t.source, unit)}</td><td>${fmt(t.wanted, unit)}</td>
          <td class="${ok ? "met" : "short"}">${fmt(t.built, unit)}</td></tr>`;
      }
      html += "</table>";
    }
    if (r.verify) {
      let m = 0, n = 0;
      for (const [cm, cn] of Object.values(r.verify)) { m += cm; n += cn; }
      html += `<p>Matches the source: ${m} / ${n} fields (${(100 * m / Math.max(n, 1)).toFixed(2)} %)</p>`;
    }
    if (r.same) html += `<p>Matches the source: ${r.same.blocks} of ${r.same.of} blocks the same${r.same.differences.length ? "" : ", no differences"}</p>`;
    if (r.check) html += `<p class="${r.check.ok === false ? "short" : r.check.ok === null ? "note" : "met"}">Game check: ${r.check.text}</p>`;
    out.innerHTML = html;
    if (r.stretch) {
      const p = document.createElement("p");
      p.textContent = r.stretch.charAt(0).toUpperCase() + r.stretch.slice(1);
      out.appendChild(p);
    }
    if (r.variant) {                                // what a variant keeps from its source (verify.variant_check)
      const p = document.createElement("p");
      p.className = r.variant.ok ? "met" : "short";
      const changed = r.variant.lines.filter(l => l.includes("(source"));
      p.textContent = r.variant.ok ? "Variant check: rooms, walk and conveyor networks hold as in the source"
        : "Variant check: changed from the source: " + changed.map(l => l.replace(/\s+/g, " ").trim()).join("; ");
      out.appendChild(p);
    }
    const det = document.createElement("details");
    det.innerHTML = "<summary>Build log</summary>";
    const pre = document.createElement("pre");
    pre.style.cssText = "white-space:pre-wrap;font:11px/1.4 ui-monospace,Consolas,monospace";
    pre.textContent = r.log.map(([s, t]) => s.padEnd(10) + " " + t).join("\n");
    det.appendChild(pre);
    // placement warnings: pieces off their preferred place, with the knobs that would allow it (shown, not buried)
    const warns = r.log.filter(([s]) => s === "warning");
    if (warns.length) {
      const w = document.createElement("div");
      w.className = "warn";
      w.innerHTML = `<b>${warns.length} placement warning${warns.length > 1 ? "s" : ""}</b>`;
      for (const [, t] of warns) {
        const p = document.createElement("p");
        p.textContent = t;
        w.appendChild(p);
      }
      out.appendChild(w);
    }
    out.appendChild(det);
  }
  return true;
}

{
  const el = document.getElementById("surround");     // no reload: only the backdrop and reflections change
  el.value = surround;
  el.addEventListener("change", () => { surround = el.value; store("se-surround", surround); setSurroundings(); });
}
// Graphics quality: a preset sets the model detail, the texture size and the screens together; changing any of
// them by hand makes it Custom. Each device keeps its own.
const QUALITY = { low: { detail: 3, tex: 0, screens: "off" }, medium: { detail: 2, tex: 512, screens: "auto" },
  high: { detail: 0, tex: 1024, screens: "auto" }, ultra: { detail: 0, tex: 2048, screens: "auto" } };
function qualityNow() {
  return Object.keys(QUALITY).find(k => QUALITY[k].detail === detail && QUALITY[k].tex === texSize && QUALITY[k].screens === screensMode) || "custom";
}
function reloadView() { if (currentSrc) load(currentSrc, { asBuild: true, keepCamera: true, analysisKey: viewKey, label: "the view" }); }
function showGraphics() {
  document.getElementById("detail").value = String(detail);
  document.getElementById("tex-size").value = String(texSize);
  document.getElementById("screens").value = screensMode;
  document.getElementById("quality").value = qualityNow();
}
for (const [id, key, set] of [["detail", "se-detail", v => { detail = +v; }], ["tex-size", "se-tex", v => { texSize = +v; }],
  ["screens", "se-screens", v => { screensMode = v; }]]) {
  const el = document.getElementById(id);
  el.addEventListener("change", () => {
    set(el.value);
    store(key, el.value);
    showGraphics();
    reloadView();
  });
}
for (const [id, key, read] of [["st-list", "se-st-list", el => el.value], ["st-cuts", "se-st-cuts", el => el.checked],
  ["st-zones", "se-st-zones", el => el.checked], ["st-ruler", "se-st-ruler", el => el.checked],
  ["st-bl", "se-st-bl", el => el.value], ["st-wl", "se-st-wl", el => el.value],
  ["st-bruler", "se-st-bruler", el => el.checked], ["st-wruler", "se-st-wruler", el => el.checked]]) {
  const el = document.getElementById(id);
  el.addEventListener(el.type === "text" ? "input" : "change", () => {
    const v = read(el);
    stSettings[id.slice(3)] = v;
    store(key, typeof v === "boolean" ? (v ? "1" : "0") : v);
    drawStations();
  });
}
showStationSettings();
document.getElementById("quality").addEventListener("change", e => {
  const q = QUALITY[e.target.value];
  if (!q) { showGraphics(); return; }                 // Custom: as the three settings stand
  detail = q.detail; texSize = q.tex; screensMode = q.screens;
  store("se-detail", String(detail)); store("se-tex", String(texSize)); store("se-screens", screensMode);
  showGraphics();
  reloadView();
});
if (!["off", "auto", "on", "offline"].includes(screensMode)) screensMode = "auto";
showGraphics();
{
  const sel = document.getElementById("auto-analyse"), lim = document.getElementById("auto-limit"), row = document.getElementById("auto-limit-row");
  if (!["always", "limit", "never"].includes(autoAnalyse)) autoAnalyse = "limit";
  sel.value = autoAnalyse; lim.value = String(autoLimit); row.hidden = autoAnalyse !== "limit";
  sel.addEventListener("change", () => { autoAnalyse = sel.value; store("se-auto-analyse", autoAnalyse); row.hidden = autoAnalyse !== "limit"; });
  lim.addEventListener("change", () => { autoLimit = Math.max(0, +lim.value || 0); store("se-auto-limit", String(autoLimit)); });
}

function genOf(src) {                        // the chain's generation a blueprint is, or 0
  const g = chain && chain.gens.find(x => x.src === src);
  return g ? g.n : 0;
}
function viewUI() {                          // the view list: Source, each generation, a working copy if there's one
  const host = document.getElementById("view-list");
  if (!host) return;
  sharePublish("design");
  host.innerHTML = "";
  const add = (label, n, title) => {
    const b = document.createElement("button");
    b.textContent = label;
    b.title = title;
    b.setAttribute("aria-pressed", String(shownGen === n));
    b.addEventListener("click", () => selectGen(n));
    host.appendChild(b);
  };
  add("Source", 0, "The loaded blueprint as it is");
  for (const g of (chain ? chain.gens : [])) {
    const t = Object.entries(g.request.targets || {}).map(([k, v]) => k + " " + v).join(", ");
    const s = g.request.stretch && g.request.stretch.by ? `stretch +${g.request.stretch.by}` : "";
    add(String(g.n), g.n, `Generation ${g.n}, built ${g.time} from ${g.parent ? "generation " + g.parent : "the source"}` +
      ([s, t].filter(Boolean).length ? ": " + [s, t].filter(Boolean).join("; ") : "") +
      (g.warnings ? ` (${g.warnings} warning${g.warnings > 1 ? "s" : ""})` : ""));
  }
  const hasWork = !!((buildSrc && !genOf(buildSrc)) || working);
  if (hasWork) add(live.on ? "live" : "working copy", -1,
    "The ship as it stands, not a generation yet (live steps, hand edits or a restored build): Generate from this generation keeps it");
  document.getElementById("view-prev").disabled = shownGen === 0;
  const last = hasWork ? -1 : (chain ? chain.gens.length : 0);
  document.getElementById("view-next").disabled = shownGen === last;
  const bt = document.getElementById("build-this");
  bt.disabled = shownGen === 0 || building || shareBusy();
  const later = chain && shownGen > 0 ? chain.gens.length - shownGen : 0;
  document.getElementById("view-note").textContent = shownGen > 0 && later
    ? `generating from ${shownGen} drops ${later} later generation${later > 1 ? "s" : ""}` : "";
}
async function showBuild(on) {
  shownGen = on && buildSrc ? (genOf(buildSrc) || -1) : 0;
  if (shownGen > 0) baseGen = shownGen;
  viewUI();
  if (on && buildSrc) await load(buildSrc, { asBuild: true, keepCamera: true, label: shownGen > 0 ? "generation " + shownGen : "the generated ship",
                                              analysisKey: buildSrc + "#" + (shownGen > 0 ? chain.gens[shownGen - 1].time : buildCount) });
  else if (designSrc) await load(designSrc, { asBuild: true, keepCamera: true, label: "the source" });
}
let working = null;                          // the working copy's blueprint, while a generation is shown instead
async function selectGen(n, settings) {      // show the source (0), a generation (n) or the working copy (-1)
  if (bm.on) return;
  if (buildSrc && !genOf(buildSrc)) working = buildSrc;
  if (n === 0) { await showBuild(false); return; }
  if (n < 0) { if (working) { buildSrc = working; await showBuild(true); } return; }
  const g = chain && chain.gens[n - 1];
  if (!g) return;
  buildSrc = g.src;
  if (settings) working = null;              // just built: the working copy it came from is this generation now
  await showBuild(true);
  // its settings in the panel, on its parent's values
  live.muted = true;
  clearTimeout(live.timer);
  try {
    if (await rebase(n === 1 ? designSrc : chain.gens[n - 2].src)) applySettings(settings || g.request);
    document.getElementById("build-status").textContent = `generation ${n} of ${chain.gens.length}: its settings, relative to ` +
      (n === 1 ? "the source" : "generation " + (n - 1));
    if (live.on) { live.cur = live.anchor = buildSrc; live.steps = 0; live.history = []; live.panel = buildRequest(); liveUI(); }
  } finally { setTimeout(() => { clearTimeout(live.timer); live.muted = false; }, 700); }
}
function cycleGen(step) {
  const order = [0, ...(chain ? chain.gens.map(g => g.n) : []), ...((buildSrc && !genOf(buildSrc)) || working ? [-1] : [])];
  const i = order.indexOf(shownGen);
  const j = Math.max(0, Math.min(order.length - 1, (i < 0 ? 0 : i) + step));
  if (order[j] !== shownGen) selectGen(order[j]);
}
document.getElementById("view-prev").addEventListener("click", () => cycleGen(-1));
document.getElementById("view-next").addEventListener("click", () => cycleGen(1));
window.addEventListener("keydown", e => {
  if (bm.on || e.ctrlKey || e.metaKey || e.altKey || (e.target.closest && e.target.closest("input, select, textarea"))) return;
  if (document.getElementById("view-switch").hidden) return;
  if (e.key === "[") cycleGen(-1);
  if (e.key === "]") cycleGen(1);
});
document.getElementById("build-this").addEventListener("click", () => {
  if (!designSrc || !buildSrc || shownGen === 0) return;
  const req = buildRequest();
  req.src = buildSrc;                        // the generation shown (or the working copy), as the parent
  req.chain = { id: chain ? chain.id : null, parent: shownGen > 0 ? shownGen : (chain ? Math.min(baseGen, chain.gens.length) : 0),
    source: designSrc };
  build(req);
});

const fid = document.getElementById("fid"), fidVal = document.getElementById("fid-val");
fid.addEventListener("input", () => { fidVal.value = parseFloat(fid.value).toFixed(2); });
fidVal.addEventListener("input", () => { const v = parseFloat(fidVal.value); if (!isNaN(v)) fid.value = Math.min(1, Math.max(0, v)); });
fidVal.addEventListener("change", () => { fidVal.value = parseFloat(fid.value).toFixed(2); });
document.getElementById("build").addEventListener("click", () => build(buildRequest()));

// settings out and in: the build request as a file (the server logs every build too: build/generator/viewer/)
// Save as / download: whichever version is in view (the source, a generation, a live step, a working copy): the
// blueprint the view was drawn from, currentSrc
function shownName() {
  const src = currentSrc || designSrc || "";
  let base = (designInfo && designInfo.name) || src.split(/[\\/:]/).filter(Boolean).pop() || "Blueprint";
  if (src.startsWith("local:") && src === designSrc) base = src.slice(6);
  if (src !== designSrc) base += shownGen ? ` gen ${shownGen}` : " (modified)";
  return base;
}

async function saveAs() {
  const src = currentSrc;
  if (!src) return;
  const name = prompt("Save the blueprint shown to the game's local blueprints as:", shownName());
  if (!name) return;
  const note = (msg) => { for (const id of ["save-note", "build-status"]) { const e = document.getElementById(id); if (e) e.textContent = msg; } };
  note("Saving ...");
  let r = await fetch("/api/save", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ src, name }) });
  let d = await r.json();
  if (r.status === 409 && d.exists) {
    if (!confirm(`"${d.name}" is already in the local blueprints. Replace it?`)) { note("Not saved."); return; }
    r = await fetch("/api/save", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ src, name, overwrite: true }) });
    d = await r.json();
  }
  note(d.ok ? `Saved as local:${d.name} (in the game: F10, local blueprints).` : (d.error || "Couldn't save."));
}

document.getElementById("save-as").addEventListener("click", saveAs);
document.getElementById("build-save-as").addEventListener("click", saveAs);
document.getElementById("download-bp").addEventListener("click", () => {
  if (!currentSrc) return;
  const a = document.createElement("a");
  a.href = "/api/blueprint-file?src=" + encodeURIComponent(currentSrc) + "&name=" + encodeURIComponent(shownName());
  a.click();
});

document.getElementById("export-settings").addEventListener("click", () => {
  if (!designSrc) return;
  const req = buildRequest();
  const blob = new Blob([JSON.stringify({ note: "SE generator build settings (python -m generator replay FILE)",
    exported: new Date().toISOString(), request: req }, null, 1)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "se-gen-settings-" + (designSrc.split(/[\\/:]/).pop() || "design").replace(/\W+/g, "_") + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
});
document.getElementById("import-settings").addEventListener("click", () => document.getElementById("import-file").click());
document.getElementById("import-file").addEventListener("change", async e => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  let req;
  try { const j = JSON.parse(await f.text()); req = j.request || j; }
  catch (err) { showMsg("error", "Import failed").appendChild(Object.assign(document.createElement("pre"), { textContent: String(err) })); return; }
  if (req.src && req.src !== designSrc) {
    showMsg("warning", "Imported settings are for another design").appendChild(Object.assign(document.createElement("pre"),
      { textContent: `${req.src}\n\nLoad that design first, then import again (the settings are kept as they are).` }));
    return;
  }
  applySettings(req);
  build(Object.assign({}, req, { src: designSrc }));
});
document.getElementById("reset-targets").addEventListener("click", () => {
  for (const tr of document.querySelectorAll("#targets tbody tr")) {
    tr.querySelector("select").value = "x";
    tr.querySelector("input").value = 1;
    tr.querySelector(".wanted").textContent = "";
    tr.classList.remove("changed");
  }
  fid.value = 1; fidVal.value = "1.00";
  for (const cb of document.querySelectorAll("#stage-rows input[type=checkbox]")) { cb.checked = false; cb.dispatchEvent(new Event("change")); }
  for (const rg of document.querySelectorAll("#stage-rows input[type=range]")) { rg.value = 1; rg.dispatchEvent(new Event("input")); }
  document.getElementById("style").value = STYLE_SOURCE;
  if (placeInfo) fillRules(placeInfo);
  if (ceilInfo) fillCeilings(ceilInfo);
  for (const sel of document.querySelectorAll("#style-layers select")) sel.value = "";
  setDlcs("all");
  // the rest of the panel (stretch, bay, wings, zones, mirroring, pins, hosts ...) back to the source's too
  applySettings({ fidelity: 1, seed: 1, symmetric: true, check: false, stages: {}, targets: {}, auto: [], stretch: null,
    grow: null, trace: 1 });
  saveSession();
  document.getElementById("build-status").textContent = "settings reset to the source's";
});

document.getElementById("fit").addEventListener("click", frame);
document.getElementById("analyse").addEventListener("click", () => analyse(true));
document.getElementById("zone-cut").addEventListener("change", applyZoneCut);
// a click (not a drag) on a highlighted zone selects it, or clears it
{
  let down = null;
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  canvas.addEventListener("pointerdown", e => { down = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", e => {
    if (bm.on || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4 || !roomsGroup || !roomsGroup.visible) return;
    const r = canvas.getBoundingClientRect();
    ndc.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(zoneMeshes.filter(m => m.visible), false)[0];
    if (hit) toggleZone(hit.object.userData.zone);
  });
}
document.getElementById("show-rooms").addEventListener("change", e => { if (roomsGroup) roomsGroup.visible = e.target.checked; });
document.getElementById("show-frame").addEventListener("change", e => {
  if (frameGroup) frameGroup.visible = e.target.checked;
  document.getElementById("axis-legend").hidden = !(frameGroup && e.target.checked);
});

// the legend for the frame drawn over the design (bottom right of the view): which arrow is which
function showAxisLegend(f) {
  const el = document.getElementById("axis-legend");
  el.hidden = !document.getElementById("show-frame").checked;
  const sig = shownAnalysis?.text?.match(/frame: forward (\w+), up (\w+) \(([^)]*)\)/);
  document.getElementById("axis-legend-src").textContent = sig
    ? `the grid's ${sig[1]} is forward and ${sig[2]} is up (from: ${sig[3]})` : "";
}
document.getElementById("grid").addEventListener("click", () => {
  if (gridHelper) { scene.remove(gridHelper); gridHelper = null; return; }
  gridHelper = new THREE.GridHelper(400, 160, 0x445060, 0x2a3038);
  scene.add(gridHelper);
  placeGrid();
});

resize();
setupCutawayControls();

// ---- build mode (phase 7): select, move, rotate and set blocks by hand. Edits are a list the server applies to the
// blueprint shown when build mode began (edit.py), writing a new one; the view reloads it.
const DIRV = { Forward: [0, 0, -1], Backward: [0, 0, 1], Left: [-1, 0, 0], Right: [1, 0, 0], Up: [0, 1, 0], Down: [0, -1, 0] };
const DIRN = Object.fromEntries(Object.entries(DIRV).map(([k, v]) => [v.join(","), k]));
const BUILD_KEY = "se-generator.build-settings";
const KEY_ACTIONS = [["forward", "Forward", "KeyW"], ["left", "Left", "KeyA"], ["back", "Back", "KeyS"], ["right", "Right", "KeyD"],
  ["up", "Up", "Space"], ["down", "Down", "ShiftLeft"]];
const ROT_KEYS = { PageUp: ["right", 1], PageDown: ["right", -1], Home: ["up", 1], End: ["up", -1], Insert: ["forward", 1], Delete: ["forward", -1] };
let buildSet = { relative: "camera", palette: "default", keys: Object.fromEntries(KEY_ACTIONS.map(([a, , k]) => [a, k])) };
try { buildSet = Object.assign(buildSet, JSON.parse(localStorage.getItem(BUILD_KEY) || "{}")); } catch (e) { /* defaults */ }
function saveBuildSet() { try { localStorage.setItem(BUILD_KEY, JSON.stringify(buildSet)); } catch (e) { /* not kept */ } }
// sel: the block picked last (its settings show); sels: the whole selection (a group moves, turns and goes as
// one); mirror: mirrored editing's planes, each a cell coordinate of the main grid's axis
const bm = { on: false, base: null, src: null, edits: [], grids: [], cellOf: [], sel: null, sels: [], hl: null, busy: false,
  mirror: { x: { on: false, at: null }, y: { on: false, at: null }, z: { on: false, at: null } }, mirrorHl: null };

function gridMat(g) {                       // a grid's cell -> scene: R (columns: its axes), pos, size
  const R = g.R;
  return new THREE.Matrix4().set(R[0][0], R[0][1], R[0][2], g.pos[0], R[1][0], R[1][1], R[1][2], g.pos[1],
    R[2][0], R[2][1], R[2][2], g.pos[2], 0, 0, 0, 1);
}
async function bmLoadBlocks() {
  const r = await (await fetch("/api/blocks?src=" + encodeURIComponent(bm.src))).json();
  if (r.error) { document.getElementById("build-status").textContent = r.error; return; }
  bm.grids = r.grids;
  bm.palette = r.palette || [];            // the colour and skin pairs in use, most used first; every skin there is
  bm.skins = r.skins || [];
  try { cpDraw(); } catch (e) { /* (before the palette painter is set up) */ }
  bm.manual = new Set((r.manual || []).map(m => (m.grid || 0) + ":" + m.min.join(",")));   // the hand-placed anchors
  bm.zones = r.zones || [];
  try { const at = rm.next || rm.sel; if (at) rmFetch(at.grid, at.seed, false, true); } catch (e) { /* (before room select is set up) */ }                 // the zones painted on the ship shown (its own and its parents': edit.py)
  bm.cellOf = r.grids.map(g => {
    const m = new Map();
    for (const b of g.blocks) for (const c of b.cells) m.set(c.join(","), b);
    return m;
  });
}
// the panel's cutaway and analysis controls, moved into build mode's View popup while building (the same elements:
// their state and listeners go with them), and back on leaving
const bvHome = [];
function bvMove(into) {
  if (into && !bvHome.length) {
    for (const [id, host] of [["cutaway", "bv-cut"], ["analysis-box", "bv-ana"]]) {
      const el = document.getElementById(id), mark = document.createComment(id);
      el.parentNode.insertBefore(mark, el);
      document.getElementById(host).appendChild(el);
      bvHome.push([el, mark]);
    }
  } else if (!into) {
    for (const [el, mark] of bvHome.splice(0)) { mark.parentNode.insertBefore(el, mark); mark.remove(); }
  }
}

// panels over the view can be dragged by any part that isn't a control, and are kept inside the view (a panel that
// opens partly off screen is pulled back in); where each was left is remembered
const POP_KEY = "se-generator.panels";
let popPos = {};
try { popPos = JSON.parse(localStorage.getItem(POP_KEY) || "{}") || {}; } catch (e) { popPos = {}; }
function placePop(el, left, top) {
  const host = el.offsetParent || document.querySelector("main");
  const W = host.clientWidth, H = host.clientHeight;
  if (el.id === "build-menu" && !el.style.height) el.style.height = el.offsetHeight + "px";   // it was stretched top to bottom
  left = Math.max(4, Math.min(left, W - el.offsetWidth - 4));
  top = Math.max(4, Math.min(top, H - el.offsetHeight - 4));
  Object.assign(el.style, { left: left + "px", top: top + "px", right: "auto", bottom: "auto" });
  return [left, top];
}
function clampPop(el) {                      // back inside the view, at its remembered place if it has one
  if (el.hidden || !el.offsetParent) return;
  const host = el.offsetParent.getBoundingClientRect(), r = el.getBoundingClientRect();
  const kept = popPos[el.id];
  const out = r.left < host.left || r.top < host.top || r.right > host.right || r.bottom > host.bottom;
  if (kept || out || el.style.left) placePop(el, kept ? kept[0] : r.left - host.left, kept ? kept[1] : r.top - host.top);
}
function movable(el) {
  el.classList.add("movable");
  let from = null;
  el.addEventListener("pointerdown", e => {
    if (e.button !== 0 || e.target.closest("input, select, textarea, button, a, summary, label, pre, [contenteditable]")) return;
    const r = el.getBoundingClientRect();
    if (e.clientX > r.left + el.clientLeft + el.clientWidth || e.clientY > r.top + el.clientTop + el.clientHeight) return;   // its scrollbar
    const host = el.offsetParent.getBoundingClientRect();
    from = { x: e.clientX, y: e.clientY, left: r.left - host.left, top: r.top - host.top, moved: false };
    el.setPointerCapture(e.pointerId);
  });
  el.addEventListener("pointermove", e => {
    if (!from) return;
    const dx = e.clientX - from.x, dy = e.clientY - from.y;
    if (!from.moved && Math.hypot(dx, dy) < 4) return;
    from.moved = true;
    el.classList.add("dragging");
    popPos[el.id] = placePop(el, from.left + dx, from.top + dy);
    e.preventDefault();
  });
  const end = e => {
    if (!from) return;
    if (from.moved) { try { localStorage.setItem(POP_KEY, JSON.stringify(popPos)); } catch (err) { /* not kept */ } }
    from = null;
    el.classList.remove("dragging");
    try { el.releasePointerCapture(e.pointerId); } catch (err) { /* already released */ }
  };
  el.addEventListener("pointerup", end);
  el.addEventListener("pointercancel", end);
  new MutationObserver(() => requestAnimationFrame(() => clampPop(el))).observe(el, { attributes: true, attributeFilter: ["hidden"] });
  new ResizeObserver(() => clampPop(el)).observe(el);          // its content grew (a long settings list): still inside
}
const MOVABLE = ["comp-pop", "block-pop", "build-settings", "build-report", "build-view", "build-menu", "build-help", "build-mirror", "build-zones", "build-paint", "build-room"];
for (const id of MOVABLE) movable(document.getElementById(id));
window.addEventListener("resize", () => { for (const id of MOVABLE) clampPop(document.getElementById(id)); });
document.getElementById("build-view-btn").addEventListener("click", () => {
  const p = document.getElementById("build-view");
  p.hidden = !p.hidden;
});
document.getElementById("bv-close").addEventListener("click", () => { document.getElementById("build-view").hidden = true; });

async function enterBuild(from) {            // from: another page's build mode ({base, src, edits}), in a shared instance
  if (!currentSrc) return;
  bvMove(true);
  bm.on = true; bm.base = from?.base || currentSrc; bm.src = from?.src || currentSrc; bm.edits = from?.edits || []; bm.sel = null;
  document.body.classList.add("building");
  document.getElementById("build-ui").hidden = false;
  document.getElementById("build-mode").setAttribute("aria-pressed", "true");
  resize();
  document.getElementById("build-status").textContent = "reading the blocks ...";
  await bmLoadBlocks();
  document.getElementById("build-status").textContent = bm.grids.length ? (bm.edits.length ? `${bm.edits.length} edit${bm.edits.length > 1 ? "s" : ""}` : "no edits yet") : "";
  document.getElementById("build-validate").hidden = !bm.edits.length;
  bmUndoState();
  bmMenu();
  zpDraw();                                  // zones painted before (a chain's, a shared page's)
  sharePublish("build");
}
function exitBuild() {
  bm.on = false;
  if (zp.mode) zpMode(zp.mode);
  document.getElementById("build-zones").hidden = true;
  zpDraw();
  if (cp.mode) cpMode(cp.mode);
  document.getElementById("build-paint").hidden = true;
  rmSet(false);
  document.getElementById("build-mirror").hidden = true;
  bmMirrorDraw();
  bmSelect(null);
  bmChoose(null);
  document.body.classList.remove("building");
  bvMove(false);
  document.getElementById("build-view").hidden = true;
  document.getElementById("build-ui").hidden = true;
  document.getElementById("build-mode").setAttribute("aria-pressed", "false");
  resize();
  if (bm.edits.length && bm.src !== bm.base) {         // the edited ship stays in view, as the generated one
    buildSrc = bm.src; buildCount += 1;
    document.getElementById("view-switch").hidden = false;
    shownGen = -1;
    viewUI();
  }
  sharePublish("build");
}
function bmUndoState() { document.getElementById("build-undo").disabled = !bm.edits.length || bm.busy; }

// The first thing under the pointer that the cutaway leaves in view: the cut side of a block is hidden by clipping
// planes when it's drawn, which a ray doesn't know of (it would pick the hidden hull over the room behind it).
function seenHits(ray, meshes) {
  return ray.intersectObjects(meshes, false).filter(h => solidPlanes.every(pl => pl.distanceToPoint(h.point) >= -1e-4));
}
function seenHit(ray, meshes) { return seenHits(ray, meshes)[0] || null; }
function bmPick(e) {                         // the block under the pointer: {g, b} or null
  const r = canvas.getBoundingClientRect();
  const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  const ray = new THREE.Raycaster();
  ray.setFromCamera(ndc, camera);
  const meshes = design.children.filter(o => o.isInstancedMesh && o.visible && !o.userData.faded);
  const hits = seenHits(ray, meshes);
  if (!hits.length) return null;
  // the block drawn there: the hit instance's own centre names it (a thin piece, a wall panel or a catwalk, sits at
  // its cell's edge, so a point just behind the hit can lie in the next cell). A mesh that's no block (the edge
  // trims drawn between armour blocks) is passed through to what's behind it
  for (const hit of hits) {
    if (hit.instanceId === undefined || !hit.object.userData.orig) continue;
    const c = new THREE.Vector3().setFromMatrixPosition(new THREE.Matrix4().fromArray(hit.object.userData.orig, hit.instanceId * 16));
    for (let gi = 0; gi < bm.grids.length; gi++) {
      const g = bm.grids[gi];
      const l = c.clone().applyMatrix4(gridMat(g).invert()).divideScalar(g.size);
      const seen = new Set();
      for (const x of [Math.floor(l.x), Math.ceil(l.x)]) for (const y of [Math.floor(l.y), Math.ceil(l.y)]) for (const z of [Math.floor(l.z), Math.ceil(l.z)]) {
        const blk = bm.cellOf[gi].get([x, y, z].join(","));
        if (!blk || seen.has(blk)) continue;
        seen.add(blk);
        const n = blk.cells.length, mid = [0, 1, 2].map(i => blk.cells.reduce((t, cell) => t + cell[i], 0) / n);
        if (Math.abs(mid[0] - l.x) + Math.abs(mid[1] - l.y) + Math.abs(mid[2] - l.z) < 0.3) return { g: gi, b: blk, how: "mesh" };
      }
    }
  }
  const hit = hits[0];
  for (let gi = 0; gi < bm.grids.length; gi++) {            // else the cell just behind the first hit
    const g = bm.grids[gi];
    const inv = gridMat(g).invert();
    const p = hit.point.clone().addScaledVector(ray.ray.direction, g.size * 0.3).applyMatrix4(inv).divideScalar(g.size);
    const b = bm.cellOf[gi].get([Math.round(p.x), Math.round(p.y), Math.round(p.z)].join(","));
    if (b) return { g: gi, b };
  }
  return null;
}
// The selection: bmSelect(s) picks one block (or none); how "toggle" adds or removes it (Ctrl+click), "box" takes
// every block in the box of cells from the last one picked to it (Shift+click: a line, a plane, a block of cells);
// bmSelectMany(list) sets a group. One grid at a time: a group is edited as one edit on its grid.
function bmSelect(s, how) {
  let list = s ? [s] : [];
  if (s && how === "toggle") {
    const same = bm.sels.filter(x => x.g === s.g);
    list = same.some(x => x.b === s.b) ? same.filter(x => x.b !== s.b) : [...same, s];
  } else if (s && how === "box" && bm.sel && bm.sel.g === s.g) {
    const cs = [...bm.sel.b.cells, ...s.b.cells];
    const lo = [0, 1, 2].map(i => Math.min(...cs.map(c => c[i]))), hi = [0, 1, 2].map(i => Math.max(...cs.map(c => c[i])));
    const got = new Set(bm.sels.filter(x => x.g === s.g).map(x => x.b));
    for (let x = lo[0]; x <= hi[0]; x++) for (let y = lo[1]; y <= hi[1]; y++) for (let z = lo[2]; z <= hi[2]; z++) {
      const b = bm.cellOf[s.g].get(x + "," + y + "," + z);
      if (b) got.add(b);
    }
    got.delete(s.b);
    list = [...[...got].map(b => ({ g: s.g, b })), s];        // the one clicked last: the next box starts from it
  }
  bmSelectMany(list);
}
function bmSelectMany(list) {
  try { if (pp.on) ppSet(false); } catch (e) { /* (before pick and place is set up) */ }   // a new selection puts the old one down
  if (bm.hl) { scene.remove(bm.hl); bm.hl.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); bm.hl = null; }
  bm.sels = list;
  const s = bm.sel = list.length ? list[list.length - 1] : null;
  const pop = document.getElementById("block-pop");
  sharePublish("build");
  if (!s) { pop.hidden = true; return; }
  const grp = new THREE.Group();
  const fill = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.35, depthWrite: false });
  const line = new THREE.LineBasicMaterial({ color: 0xffffff });
  for (const x of list) {
    const g = bm.grids[x.g], cells = x.b.cells;
    const mn = [0, 1, 2].map(i => Math.min(...cells.map(c => c[i]))), mx = [0, 1, 2].map(i => Math.max(...cells.map(c => c[i])));
    const S = g.size, size = mx.map((v, i) => (v - mn[i] + 1) * S * 1.03);
    const geo = new THREE.BoxGeometry(...size);
    const one = new THREE.Group();
    one.add(new THREE.Mesh(geo, fill));
    one.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), line));
    const centre = new THREE.Vector3(...mn.map((v, i) => (v + mx[i]) / 2 * S));
    one.matrixAutoUpdate = false;
    one.matrix.copy(gridMat(g)).multiply(new THREE.Matrix4().makeTranslation(centre.x, centre.y, centre.z));
    one.renderOrder = 5;
    grp.add(one);
  }
  scene.add(grp);
  bm.hl = grp;
  wakeRender();
  if (list.length > 1) {                                       // a group: what it holds; it moves, turns and goes as one
    const kinds = new Map();
    for (const x of list) kinds.set(x.b.key.split("/")[1], (kinds.get(x.b.key.split("/")[1]) || 0) + 1);
    document.getElementById("pop-title").textContent = `${list.length} blocks selected`;
    document.getElementById("pop-key").textContent = [...kinds].sort((a, b) => b[1] - a[1]).slice(0, 8)
      .map(([k, n]) => (n > 1 ? n + " × " : "") + k).join(", ") + (kinds.size > 8 ? ", ..." : "") + (s.g ? ` · sub-grid ${s.g}` : "");
    document.getElementById("pop-fields").innerHTML = '<p class="note">The movement and rotation keys act on the whole group; Remove takes all of it. One edit, one Undo.</p>';
    document.getElementById("pop-apply").hidden = true;
    document.getElementById("pop-remove").textContent = "Remove blocks";
    document.getElementById("pop-wall").hidden = true;
    pop.hidden = false;
    return;
  }
  document.getElementById("pop-remove").textContent = "Remove block";
  document.getElementById("pop-wall").hidden = !isWallPiece(s.b.key);
  // the settings popup beside the view
  document.getElementById("pop-title").textContent = s.b.name || s.b.key.split("/")[1];
  document.getElementById("pop-key").textContent = `${s.b.key} · at ${s.b.min.join(", ")} · facing ${s.b.fwd}, up ${s.b.up}` +
    (s.g ? ` · sub-grid ${s.g}` : "");
  const host = document.getElementById("pop-fields");
  host.innerHTML = "";
  const fields = Object.entries(s.b.settings || {});
  if (!fields.length) host.innerHTML = '<p class="note">This block has no settings of its own.</p>';
  for (const [k, v] of fields) {
    const row = document.createElement("div");
    row.className = "knob";
    const id = "pf-" + k;
    const bool = v === "true" || v === "false";
    row.innerHTML = `<label for="${id}">${k.replace(/([a-z])([A-Z])/g, "$1 $2")}</label>` + (bool
      ? `<input type="checkbox" id="${id}" data-field="${k}" ${v === "true" ? "checked" : ""}>`
      : `<input type="text" id="${id}" data-field="${k}">`);
    if (!bool) row.querySelector("input").value = v;
    host.appendChild(row);
  }
  document.getElementById("pop-apply").hidden = !fields.length;
  pop.hidden = false;
}

async function bmApply(edit, reselect) {     // one edit more: the server rebuilds the blueprint; the view reloads it
  if (bm.busy) return;
  bm.busy = true; bmUndoState();
  const st = document.getElementById("build-status");
  st.textContent = "applying ...";
  if (edit && !Array.isArray(edit) && !edit.grid && edit.op !== "paste") {   // mirrored editing: the planes switched on (the main grid's)
    const mir = {};
    for (const a of "xyz") if (bm.mirror[a].on && bm.mirror[a].at !== null) mir[a] = bm.mirror[a].at;
    if (Object.keys(mir).length) edit = Object.assign({}, edit, { mirror: mir });
  }
  const edits = Array.isArray(edit) ? [...bm.edits, ...edit] : edit ? [...bm.edits, edit] : bm.edits;
  try {
    const r = await (await fetch("/api/edit", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ src: bm.base, edits }) })).json();
    if (r.error) { st.textContent = r.error; return; }
    // this edit's notes: its own (refused: not kept, said so) and its mirror images' (kept, said so)
    const mine = (r.notes || []).filter(n => n.startsWith(`edit ${edits.length} `));
    const refused = mine.filter(n => !/^edit \d+ \([a-z]+, the /.test(n)), images = mine.filter(n => /^edit \d+ \([a-z]+, the /.test(n));
    if (edit && !Array.isArray(edit) && refused.length) {
      st.textContent = refused[0].replace(/^edit \d+ /, "");
      return;
    }
    bm.edits = edits;
    bm.src = edits.length ? r.src : bm.base;
    const analysed = !document.getElementById("analysis").hidden;
    await load(bm.src, { asBuild: true, keepCamera: true, label: "the edited ship" });
    await bmLoadBlocks();
    if (analysed) document.getElementById("analysis-status").textContent = "edited since: Analyse runs it on the ship as it is now";
    st.textContent = (edits.length ? `${edits.length} edit${edits.length > 1 ? "s" : ""}; ${r.manual.length} hand-placed block${r.manual.length === 1 ? "" : "s"} anchored` : "no edits") +
      (edit && !Array.isArray(edit) && images.length ? " · not mirrored: " + images.map(n => n.replace(/^edit \d+ \([a-z]+, /, "").replace(/\)/, "")).join("; ") : "");
    const told = (r.notes || []).filter(n => n.startsWith(`note ${edits.length} `));     // what the edit did, in its words
    if (edit && !Array.isArray(edit) && told.length) st.textContent += " · " + told.map(n => n.replace(/^note \d+ \([^)]*\): /, "")).join("; ");
    document.getElementById("build-validate").hidden = !edits.length;
    if (reselect && reselect.ats) {                        // a group, at its new cells
      const g = reselect.g, seen = new Set();
      const list = reselect.ats.map(at => bm.cellOf[g]?.get(at.join(","))).filter(b => b && !seen.has(b) && seen.add(b)).map(b => ({ g, b }));
      bmSelectMany(list);
    } else if (reselect) {
      const g = reselect.g, b = bm.cellOf[g]?.get(reselect.at.join(","));
      bmSelect(b ? { g, b } : null);
    } else bmSelect(null);
  } catch (err) {
    st.textContent = "failed: " + err.message;
  } finally {
    bm.busy = false; bmUndoState();
    try { zpDraw(); } catch (e) { /* (before the zone painter is set up) */ }
    sharePublish("build");
  }
}

function gridAxisOf(g, v) {                 // a scene direction as the nearest grid axis (integer vector)
  const R = g.R;
  const loc = [0, 1, 2].map(j => R[0][j] * v.x + R[1][j] * v.y + R[2][j] * v.z);   // R^T v
  const k = [0, 1, 2].reduce((a, b) => Math.abs(loc[b]) > Math.abs(loc[a]) ? b : a, 0);
  const out = [0, 0, 0]; out[k] = Math.sign(loc[k]) || 1;
  return out;
}
function bmAxes(g) {                         // forward, up, right as grid axes: from the camera or the grid
  let fwd, up;
  if (buildSet.relative === "grid") { fwd = designFwd.clone(); up = designUp.clone(); }
  else {
    up = camera.up.clone().applyQuaternion(camera.quaternion).normalize();
    fwd = new THREE.Vector3(); camera.getWorldDirection(fwd);
  }
  const U = gridAxisOf(g, up);
  // forward: the camera's (or grid's) forward with the up axis taken out
  const uv = new THREE.Vector3(...U);
  const R = g.R;
  const upScene = new THREE.Vector3(R[0][0] * uv.x + R[0][1] * uv.y + R[0][2] * uv.z, R[1][0] * uv.x + R[1][1] * uv.y + R[1][2] * uv.z,
    R[2][0] * uv.x + R[2][1] * uv.y + R[2][2] * uv.z);
  const f2 = fwd.clone().addScaledVector(upScene, -fwd.dot(upScene));
  if (f2.lengthSq() < 1e-6) f2.copy(fwd);
  const F = gridAxisOf(g, f2);
  const Rt = [F[1] * U[2] - F[2] * U[1], F[2] * U[0] - F[0] * U[2], F[0] * U[1] - F[1] * U[0]];   // F x U: right
  return { forward: F, up: U, right: Rt };
}
function rotated(name, axis, turns) {        // a direction name turned about an integer axis by 90° steps
  let v = DIRV[name].slice();
  for (let t = 0; t < ((turns % 4) + 4) % 4; t++) {
    const a = axis;                          // v' = a x v + (a.v) a, for a unit axis
    const d = a[0] * v[0] + a[1] * v[1] + a[2] * v[2];
    v = [a[1] * v[2] - a[2] * v[1] + d * a[0], a[2] * v[0] - a[0] * v[2] + d * a[1], a[0] * v[1] - a[1] * v[0] + d * a[2]];
  }
  return DIRN[v.map(x => Math.round(x)).join(",")];
}

window.__bm = { state: bm, apply: bmApply, select: bmSelect, pick: bmPick, src: () => currentSrc };
// for scripted tests and diagnosis: the camera, and everything a ray through a screen point hits, nearest first
window.__view = { camera, controls, gridMat, renderer, drawing: () => [renderOnce, Math.round(renderUntil), Math.round(performance.now())] };
window.__bm.probe = (x, y, n = 8) => {
  const r = canvas.getBoundingClientRect();
  const ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(((x - r.left) / r.width) * 2 - 1, -((y - r.top) / r.height) * 2 + 1), camera);
  const meshes = design.children.filter(o => o.isInstancedMesh && o.visible && !o.userData.faded);
  return ray.intersectObjects(meshes, false).slice(0, n).map(h => ({ key: h.object.userData.key, i: h.instanceId,
    d: +h.distance.toFixed(2), seen: solidPlanes.every(pl => pl.distanceToPoint(h.point) >= -1e-4),
    at: h.object.userData.orig && bm.grids[0] ? new THREE.Vector3().setFromMatrixPosition(new THREE.Matrix4().fromArray(h.object.userData.orig, h.instanceId * 16))
      .applyMatrix4(gridMat(bm.grids[0]).invert()).divideScalar(bm.grids[0].size).toArray().map(x => +x.toFixed(2)) : null }));
};   // for scripted tests (build mode's state and edits)
document.getElementById("build-mode").addEventListener("click", () => bm.on ? exitBuild() : enterBuild());
document.getElementById("build-exit").addEventListener("click", exitBuild);
document.getElementById("build-undo").addEventListener("click", () => {
  if (!bm.edits.length) return;
  const last = bm.edits[bm.edits.length - 1];
  bm.edits = bm.edits.slice(0, -1);
  bmApply(null, last.at ? { g: last.grid, at: last.at } : null);
});
document.getElementById("pop-close").addEventListener("click", () => bmSelect(null));
document.getElementById("br-close").addEventListener("click", () => { document.getElementById("build-report").hidden = true; });
document.getElementById("build-validate").addEventListener("click", async () => {
  if (bm.busy || !bm.edits.length) return;
  const st = document.getElementById("build-status"), rep = document.getElementById("build-report");
  const body = document.getElementById("br-body");
  st.textContent = "validating (air, conveyors, pathing) ...";
  bm.busy = true; bmUndoState();
  let r;
  try {
    r = await (await fetch("/api/validate", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base: bm.base, src: bm.src }) })).json();
  } catch (e) { r = { error: String(e) }; }
  bm.busy = false; bmUndoState();
  body.innerHTML = "";
  if (r.error) { body.textContent = r.error; rep.hidden = false; st.textContent = "validation failed"; return; }
  for (const c of r.checks) {
    const p = document.createElement("p");
    const state = c.state || (c.ok ? "ok" : "problem");
    p.className = state === "problem" ? "bad" : "ok";
    p.textContent = { ok: "✓ ", fixed: "🔧 fixed · ", problem: "⚠ " }[state] + c.name + ": " + c.detail;
    body.appendChild(p);
  }
  rep.hidden = false;
  if (r.repairs.length) {
    const p = document.createElement("p");
    p.className = "note";
    p.textContent = `${r.repairs.length} repair edit${r.repairs.length > 1 ? "s" : ""} added (Undo takes them back one by one).`;
    body.appendChild(p);
    await bmApply(r.repairs, null);
  } else st.textContent = "validated: nothing to repair";
});
document.getElementById("pop-apply").addEventListener("click", () => {
  const s = bm.sel;
  if (!s) return;
  const fields = {};
  for (const i of document.querySelectorAll("#pop-fields input")) {
    const v = i.type === "checkbox" ? String(i.checked) : i.value;
    if (v !== (s.b.settings || {})[i.dataset.field]) fields[i.dataset.field] = v;
  }
  if (!Object.keys(fields).length) { document.getElementById("build-status").textContent = "nothing changed"; return; }
  bmApply({ op: "set", grid: s.g, at: s.b.min, fields }, { g: s.g, at: s.b.min });
});
document.getElementById("pop-remove").addEventListener("click", () => {
  const s = bm.sel;
  if (s && bm.sels.length > 1) bmApply({ op: "remove", grid: s.g, ats: bm.sels.map(x => x.b.min) }, null);
  else if (s) bmApply({ op: "remove", grid: s.g, at: s.b.min }, null);
});
{                                            // a click (not a drag) in build mode selects a block
  let down = null;
  canvas.addEventListener("pointerdown", e => { if (bm.on) down = [e.clientX, e.clientY]; });
  canvas.addEventListener("pointerup", e => {
    if (!bm.on || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4 || bm.busy) return;
    down = null;
    if (zp.mode) return;                     // painting zones: the stroke did it
    if (rm.on) { const t = zpCell(e); if (t) rmFetch(t.g, t.cell); else document.getElementById("build-status").textContent = "no open cell there"; return; }
    if (cp.mode === "pick") { cpTake(bmPick(e)); return; }   // the colour picker: this block's colour and skin
    if (cp.mode) return;                     // painting blocks: the stroke did it
    if (pp.on) { ppDrop(e); return; }        // pick and place: the selection goes where the click is
    if (bp.key) {                            // placing: the ghost's place, when it's valid
      const t = bmTarget(e);
      if (!t) return;
      if (!t.ok) { document.getElementById("build-status").textContent = "can't place there: " + (t.why || "invalid"); return; }
      bmGhost(null);
      bmApply({ op: "add", grid: t.g, key: bp.key, min: t.min, fwd: bp.fwd, up: bp.up, like: t.like }, null);
      return;
    }
    const hit = bmPick(e);
    if (hit && (e.ctrlKey || e.metaKey)) bmSelect(hit, "toggle");
    else if (hit && e.shiftKey && bm.sel) bmSelect(hit, "box");
    else bmSelect(hit);
  });
}
window.addEventListener("keydown", e => {
  if (!bm.on || e.target.closest("input, select, textarea")) return;
  if (e.key === "Escape") { if (rm.on) rmSet(false); else if (cp.mode) cpMode(cp.mode); else if (pp.on) ppSet(false); else if (bp.key) bmChoose(null); else bmSelect(null); return; }
  if (e.code === "KeyG" && !e.ctrlKey && !e.metaKey && bm.sels.length && !bp.key) { e.preventDefault(); ppSet(!pp.on); return; }
  if (bp.key && (ROT_KEYS[e.code] || ROT_KEYS[e.key])) {       // turning the ghost
    e.preventDefault();
    const [axisName, turns] = ROT_KEYS[e.code] || ROT_KEYS[e.key];
    const axis = bmAxes(bm.grids[bp.target ? bp.target.g : 0])[axisName];
    bp.fwd = rotated(bp.fwd, axis, turns); bp.up = rotated(bp.up, axis, turns);
    if (bp.target) {
      const last = bp.target;
      const ext = extentOf(bp.size, bp.fwd, bp.up);
      const cells = [];
      for (let i = 0; i < ext[0]; i++) for (let j = 0; j < ext[1]; j++) for (let k = 0; k < ext[2]; k++)
        cells.push([last.min[0] + i, last.min[1] + j, last.min[2] + k]);
      bmGhost(Object.assign({}, last, { ext, cells, ok: cells.every(c => !bm.cellOf[last.g].has(c.join(","))) }));
    }
    return;
  }
  if ((e.ctrlKey || e.metaKey) && e.code === "KeyZ") { e.preventDefault(); document.getElementById("build-undo").click(); return; }
  if ((e.ctrlKey || e.metaKey) && (e.code === "KeyC" || e.code === "KeyX") && bm.sels.length && !bm.busy) { e.preventDefault(); ppCopy(e.code === "KeyX"); return; }
  if ((e.ctrlKey || e.metaKey) && e.code === "KeyV" && !bm.busy) { e.preventDefault(); ppPaste(); return; }
  const s = bm.sel;
  if (!s || bm.busy) return;
  const g = bm.grids[s.g];
  const act = Object.entries(buildSet.keys).find(([, code]) => code === e.code)?.[0];
  if (act) {
    e.preventDefault();
    const ax = bmAxes(g);
    const v = { forward: ax.forward, back: ax.forward.map(x => -x), up: ax.up, down: ax.up.map(x => -x),
      right: ax.right, left: ax.right.map(x => -x) }[act];
    const at = s.b.min.map((x, i) => x + v[i]);
    if (bm.sels.length > 1) {                              // the group as one: every cell of it, a step on
      bmApply({ op: "move", grid: s.g, ats: bm.sels.map(x => x.b.min), by: v },
        { g: s.g, ats: bm.sels.map(x => x.b.cells[0].map((c, i) => c + v[i])) });
      return;
    }
    bmApply({ op: "move", grid: s.g, at: s.b.min, by: v }, { g: s.g, at });
    return;
  }
  if (ROT_KEYS[e.code] || ROT_KEYS[e.key]) {
    e.preventDefault();
    const [axisName, turns] = ROT_KEYS[e.code] || ROT_KEYS[e.key];
    const axis = bmAxes(g)[axisName];
    if (bm.sels.length > 1) {                              // the group about its box's middle (as edit.py turns it)
      const cells = bm.sels.flatMap(x => x.b.cells);
      const mid = [0, 1, 2].map(i => (Math.min(...cells.map(c => c[i])) + Math.max(...cells.map(c => c[i]))) / 2);
      const tn = [0, 1, 2].filter(i => !axis[i]);
      if ((mid[tn[0]] % 1 === 0) !== (mid[tn[1]] % 1 === 0)) for (const i of tn) mid[i] = Math.trunc(mid[i]);
      const turn = c => {
        let v = c.map((x, i) => x - mid[i]);
        for (let t = 0; t < ((turns % 4) + 4) % 4; t++) {
          const d = axis[0] * v[0] + axis[1] * v[1] + axis[2] * v[2];
          v = [axis[1] * v[2] - axis[2] * v[1] + d * axis[0], axis[2] * v[0] - axis[0] * v[2] + d * axis[1], axis[0] * v[1] - axis[1] * v[0] + d * axis[2]];
        }
        return v.map((x, i) => Math.round(x + mid[i]));
      };
      bmApply({ op: "turn", grid: s.g, ats: bm.sels.map(x => x.b.min), axis, turns: ((turns % 4) + 4) % 4 },
        { g: s.g, ats: bm.sels.map(x => turn(x.b.cells[0])) });
      return;
    }
    bmApply({ op: "rotate", grid: s.g, at: s.b.min, fwd: rotated(s.b.fwd, axis, turns), up: rotated(s.b.up, axis, turns) },
      { g: s.g, at: s.b.min });
  }
});
// ---- the zone painter (the owner, 2026-10-03; decided 2026-11-15): a painted zone is a use on exactly its cells.
// Paint cells: a click or a drag over faces paints the open cell in front of each (one stroke, one "zone" edit);
// Erase releases painted cells the same way; Paint the selection gives the selected blocks' cells the zone. The
// painted cells are read from the edits (so Undo and a shared page show the same) and drawn as tinted cells.
const zp = { mode: null, stroke: null, hl: null };
function zpPainted() {                       // "g:x,y,z" -> label: the ship's painted zones, as the server keeps them
  const m = new Map();
  for (const z of bm.zones || []) for (const c of z.cells) m.set((z.grid || 0) + ":" + c.join(","), z.label);
  return m;
}
function zpDraw() {
  if (zp.hl) { scene.remove(zp.hl); zp.hl.traverse(o => { if (o.isInstancedMesh || o.isMesh) { o.geometry?.dispose(); o.material?.dispose(); } }); zp.hl = null; }
  const list = document.getElementById("bz-list");
  list.innerHTML = "";
  const painted = bm.on ? zpPainted() : new Map();
  const stroke = zp.stroke ? zp.stroke.cells : new Map();
  const byLabel = new Map();
  for (const [k, label] of painted) { if (!byLabel.has(label)) byLabel.set(label, []); byLabel.get(label).push(k); }
  for (const [label, ks] of [...byLabel].sort()) {
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `<span class="sw" style="background:${roomColour(label)}"></span><span>${label}: ${ks.length} cell${ks.length === 1 ? "" : "s"}</span><button type="button">Release</button>` +
      `<button type="button" class="wall" title="Make this zone a closed room of its own: wall pieces in every open cell beside it and a door at floor level (a zone painted in two places becomes two rooms). The room takes one more cell of the bigger room on each open side.">Wall it in</button>`;
    row.querySelector("button").addEventListener("click", () => zpRelease(ks));
    row.querySelector("button.wall").addEventListener("click", () => zpEnclose(ks));
    list.appendChild(row);
  }
  document.getElementById("build-zones-btn").textContent = painted.size ? `Zones (${byLabel.size})` : "Zones";
  if (!bm.on || (!painted.size && !stroke.size)) { wakeRender(); return; }
  const grp = new THREE.Group();
  const cells = new Map(painted);
  for (const [k, v] of stroke) cells.set(k, v);              // the stroke in hand: as it will be (null: released)
  const groups = new Map();
  for (const [k, label] of cells) {
    if (!label) continue;
    const [g, c] = k.split(":");
    const gk = g + "|" + label;
    if (!groups.has(gk)) groups.set(gk, []);
    groups.get(gk).push(c.split(",").map(Number));
  }
  const m4 = new THREE.Matrix4();
  for (const [gk, cs] of groups) {
    const [gi, label] = gk.split("|"), g = bm.grids[+gi];
    if (!g) continue;
    const S = g.size;
    const im = new THREE.InstancedMesh(new THREE.BoxGeometry(S * 0.94, S * 0.94, S * 0.94),
      new THREE.MeshBasicMaterial({ color: ROOM_COLOURS[label] ?? 0xbbbbbb, transparent: true, opacity: 0.32, depthWrite: false }), cs.length);
    const M = gridMat(g);
    cs.forEach((c, i) => im.setMatrixAt(i, m4.copy(M).multiply(new THREE.Matrix4().makeTranslation(c[0] * S, c[1] * S, c[2] * S))));
    im.instanceMatrix.needsUpdate = true;
    im.renderOrder = 4;
    grp.add(im);
  }
  scene.add(grp);
  zp.hl = grp;
  wakeRender();
}
function zpMode(mode) {
  zp.mode = zp.mode === mode ? null : mode;
  zp.stroke = null;
  if (zp.mode) { if (bp.key) bmChoose(null); if (pp.on) ppSet(false); if (cp.mode) cpMode(cp.mode); }
  document.getElementById("bz-paint").setAttribute("aria-pressed", String(zp.mode === "paint"));
  document.getElementById("bz-erase").setAttribute("aria-pressed", String(zp.mode === "erase"));
  document.getElementById("build-zones-btn").setAttribute("aria-pressed", String(!!zp.mode));
  document.getElementById("bz-note").textContent = zp.mode === "paint" ? "painting: click or drag over faces (right-drag orbits); click Paint cells again to stop"
    : zp.mode === "erase" ? "erasing: click or drag over painted cells" : "";
  canvas.style.cursor = zp.mode ? "crosshair" : "";
}
function zpCell(e) {                         // the cell the pointer paints: {g, cell} (the open cell before the face;
  const r = canvas.getBoundingClientRect();  // erasing: that cell, or the block's own when it's the painted one)
  const ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
  const meshes = design.children.filter(o => o.isInstancedMesh && o.visible && !o.userData.faded);
  const hit = seenHit(ray, meshes);
  if (!hit) return null;
  for (let gi = 0; gi < bm.grids.length; gi++) {
    const g = bm.grids[gi], inv = gridMat(g).invert();
    const cellAt = d => {
      const p = hit.point.clone().addScaledVector(ray.ray.direction, d * g.size).applyMatrix4(inv).divideScalar(g.size);
      return [Math.round(p.x), Math.round(p.y), Math.round(p.z)];
    };
    const inC = cellAt(0.3);
    if (!bm.cellOf[gi].has(inC.join(","))) continue;
    let outC = cellAt(-0.3);
    const n = outC.map((v, i) => v - inC[i]);
    if (Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]) !== 1) outC = inC.map((v, i) => v - gridAxisOf(g, ray.ray.direction)[i]);
    if (zp.mode === "erase" && !zpPainted().has(gi + ":" + outC.join(",")) && zpPainted().has(gi + ":" + inC.join(","))) return { g: gi, cell: inC };
    return bm.cellOf[gi].has(outC.join(",")) ? null : { g: gi, cell: outC };
  }
  return null;
}
function zpStroke(e, start) {
  const t = zpCell(e);
  if (start) zp.stroke = { g: t ? t.g : 0, cells: new Map(), label: zp.mode === "paint" ? document.getElementById("bz-label").value : null };
  if (!t || !zp.stroke || t.g !== zp.stroke.g) return;
  const k = t.g + ":" + t.cell.join(",");
  if (zp.stroke.cells.has(k)) return;
  zp.stroke.cells.set(k, zp.stroke.label);
  zpDraw();
}
function zpEnd() {
  const st = zp.stroke;
  zp.stroke = null;
  if (!st || !st.cells.size) { zpDraw(); return; }
  const cells = [...st.cells.keys()].map(k => k.split(":")[1].split(",").map(Number));
  bmApply({ op: "zone", grid: st.g, cells, label: st.label }, null).then(zpDraw);
}
function zpEnclose(keys) {                   // a painted zone walled in as its own room (one edit a grid: edit.py "enclose")
  const by = new Map();
  for (const k of keys) { const [g, c] = k.split(":"); if (!by.has(g)) by.set(g, []); by.get(g).push(c.split(",").map(Number)); }
  const [g, cells] = [...by][0];
  return bmApply({ op: "enclose", grid: +g, cells }, null).then(zpDraw);
}
function zpRelease(keys) {                   // a painted zone's cells released (one edit a grid)
  const by = new Map();
  for (const k of keys) { const [g, c] = k.split(":"); if (!by.has(g)) by.set(g, []); by.get(g).push(c.split(",").map(Number)); }
  const [g, cells] = [...by][0];
  bmApply({ op: "zone", grid: +g, cells, label: null }, null).then(zpDraw);
}
document.getElementById("build-zones-btn").addEventListener("click", () => {
  const p = document.getElementById("build-zones");
  p.hidden = !p.hidden;
  if (!p.hidden) { document.getElementById("build-paint").hidden = true; if (cp.mode) cpMode(cp.mode); }   // one painter at a time
  const sel = document.getElementById("bz-label");
  if (!sel.options.length) for (const k of Object.keys(ROOM_COLOURS).sort()) sel.appendChild(Object.assign(document.createElement("option"), { value: k, textContent: k }));
  if (p.hidden && zp.mode) zpMode(zp.mode);
  zpDraw();
});
document.getElementById("bz-close").addEventListener("click", () => { document.getElementById("build-zones").hidden = true; if (zp.mode) zpMode(zp.mode); });
document.getElementById("bz-paint").addEventListener("click", () => zpMode("paint"));
document.getElementById("bz-erase").addEventListener("click", () => zpMode("erase"));
document.getElementById("bz-selection").addEventListener("click", () => {
  if (!bm.sels.length) { document.getElementById("bz-note").textContent = "nothing is selected"; return; }
  const g = bm.sels[0].g;
  bmApply({ op: "zone", grid: g, cells: bm.sels.flatMap(x => x.b.cells), label: document.getElementById("bz-label").value }, null).then(zpDraw);
});
{                                            // a stroke: left button down over the view, in a paint mode
  let painting = false;
  canvas.addEventListener("pointerdown", e => {
    if (!bm.on || !zp.mode || e.button !== 0 || bm.busy) return;
    painting = true;
    controls.enabled = false;                // the drag paints; it doesn't orbit
    zpStroke(e, true);
  }, true);
  canvas.addEventListener("pointermove", e => { if (painting) zpStroke(e, false); });
  window.addEventListener("pointerup", () => {
    if (!painting) return;
    painting = false;
    controls.enabled = true;
    zpEnd();
  });
}
window.__bm.zones = { state: zp, mode: zpMode, painted: zpPainted, cell: zpCell, draw: zpDraw, enclose: zpEnclose };

// The palette painter and colour picker (the owner, 2026-10-03): a brush (a colour as the game's ColorMaskHSV, and a
// skin) from the ship's palette or the colours added (kept in this browser); it paints the blocks stroked, or the
// selection, as one "paint" edit. The picker takes the brush from a block in the view.
const CP_KEY = "se-gen-added-colours";
const cp = { mode: null, brush: null, stroke: null, hl: null, mine: [] };
try { cp.mine = JSON.parse(localStorage.getItem(CP_KEY) || "[]"); } catch (e) { cp.mine = []; }
function cpMask(hex) {                       // a display colour as the game's ColorMaskHSV (paint.py's inverse)
  const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255);
  const mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn;
  let h = 0;
  if (d) h = mx === r ? ((g - b) / d + 6) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4;
  const rd = v => Math.round(v * 10000) / 10000;
  return [rd(h / 6), rd((mx ? d / mx : 0) - 0.8), rd(mx - 0.45)];
}
function cpSame(a, b) { return !!a && !!b && a.skin === b.skin && a.hsv.every((v, i) => Math.abs(v - b.hsv[i]) < 0.002); }
function cpSet(brush) {                      // the brush: {hsv, hex, skin}
  cp.brush = brush ? { hsv: brush.hsv.slice(), hex: brush.hex, skin: brush.skin || "" } : null;
  cpDraw();
}
function cpTake(hit) {                       // the picker: a block's colour and skin become the brush
  const note = document.getElementById("bc-note");
  if (!hit) { note.textContent = "no block there"; return; }
  const b = hit.b;
  if (!b.colour) { note.textContent = (b.name || b.key.split("/")[1]) + " is unpainted: nothing to pick"; return; }
  const p = bm.palette.find(x => cpSame(x, { hsv: b.colour, skin: b.skin || "" }));
  cpSet({ hsv: b.colour, hex: p ? p.hex : "#808080", skin: b.skin || "" });
  note.textContent = "picked from " + (b.name || b.key.split("/")[1]);
  if (cp.mode === "pick") cpMode("pick");    // one pick, then the picker is put away
}
function cpDraw() {
  const sel = document.getElementById("bc-skin");
  if (sel.options.length !== bm.skins.length + 1) {
    sel.innerHTML = "";
    sel.appendChild(Object.assign(document.createElement("option"), { value: "", textContent: "(no skin)" }));
    for (const k of bm.skins) sel.appendChild(Object.assign(document.createElement("option"), { value: k, textContent: k.replace(/_/g, " ") }));
  }
  const fill = (id, list, none) => {
    const host = document.getElementById(id);
    host.innerHTML = "";
    if (!list.length) { host.innerHTML = `<p class="note">${none}</p>`; return; }
    for (const p of list) {
      const b = document.createElement("button");
      b.type = "button";
      b.style.background = p.hex;
      b.textContent = p.skin ? "s" : "";
      b.title = p.hex + (p.skin ? ", " + p.skin.replace(/_/g, " ") : "") + (p.n ? `: ${p.n} block${p.n === 1 ? "" : "s"}` : "");
      b.setAttribute("aria-label", b.title);
      b.setAttribute("aria-pressed", String(cpSame(p, cp.brush)));
      b.addEventListener("click", () => cpSet(p));
      host.appendChild(b);
    }
  };
  fill("bc-ship", bm.palette || [], "no painted blocks");
  fill("bc-mine", cp.mine, "none yet: choose a colour and Add to the palette");
  const br = cp.brush;
  document.getElementById("bc-sw").style.background = br ? br.hex : "none";
  document.getElementById("bc-name").textContent = br ? br.hex + (br.skin ? ", " + br.skin.replace(/_/g, " ") : ", no skin") : "no colour chosen";
  if (br) { sel.value = br.skin; document.getElementById("bc-new").value = br.hex; }
  document.getElementById("bc-forget").disabled = !cp.mine.some(p => cpSame(p, br));
  if (cp.hl) { scene.remove(cp.hl); cp.hl.traverse(o => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } }); cp.hl = null; }
  if (bm.on && cp.stroke && cp.stroke.blocks.size && br) {   // the stroke in hand, in the brush's colour
    const g = bm.grids[cp.stroke.g], S = g.size, M = gridMat(g);
    const grp = new THREE.Group();
    for (const b of cp.stroke.blocks) {
      const mn = [0, 1, 2].map(i => Math.min(...b.cells.map(c => c[i]))), mx = [0, 1, 2].map(i => Math.max(...b.cells.map(c => c[i])));
      const m = new THREE.Mesh(new THREE.BoxGeometry(...[0, 1, 2].map(i => (mx[i] - mn[i] + 1.04) * S)),
        new THREE.MeshBasicMaterial({ color: br.hex, transparent: true, opacity: 0.6, depthWrite: false }));
      m.applyMatrix4(new THREE.Matrix4().copy(M).multiply(new THREE.Matrix4().makeTranslation(...[0, 1, 2].map(i => (mn[i] + mx[i]) / 2 * S))));
      m.renderOrder = 4;
      grp.add(m);
    }
    scene.add(grp);
    cp.hl = grp;
  }
  wakeRender();
}
function cpMode(mode) {                      // "brush" (strokes paint), "pick" (a click takes a block's colour), or off
  cp.mode = cp.mode === mode ? null : mode;
  cp.stroke = null;
  if (cp.mode) { if (zp.mode) zpMode(zp.mode); if (bp.key) bmChoose(null); if (pp.on) ppSet(false); }
  document.getElementById("bc-paint").setAttribute("aria-pressed", String(cp.mode === "brush"));
  document.getElementById("bc-pick").setAttribute("aria-pressed", String(cp.mode === "pick"));
  document.getElementById("build-paint-btn").setAttribute("aria-pressed", String(!!cp.mode));
  document.getElementById("bc-note").textContent = cp.mode === "brush" ? "painting: click or drag over blocks (Alt+click picks a colour; right-drag orbits); click Paint blocks again to stop"
    : cp.mode === "pick" ? "click a block to take its colour and skin" : "";
  canvas.style.cursor = cp.mode ? "crosshair" : "";
  cpDraw();
}
function cpEdit(g, ats) {                    // the paint edit for those blocks, by what "Paint with" says; null: no brush
  const what = document.getElementById("bc-what").value, br = cp.brush;
  if (!br) { document.getElementById("bc-note").textContent = "choose a colour first"; return null; }
  const ed = { op: "paint", grid: g };
  if (ats.length > 1) ed.ats = ats; else ed.at = ats[0];
  if (what !== "skin") ed.colour = br.hsv;
  if (what !== "colour") ed.skin = br.skin;
  return ed;
}
function cpStroke(e, start) {
  const t = bmPick(e);
  if (start) cp.stroke = { g: t ? t.g : 0, blocks: new Set() };
  if (!t || !cp.stroke || t.g !== cp.stroke.g || cp.stroke.blocks.has(t.b)) return;
  cp.stroke.blocks.add(t.b);
  cpDraw();
}
function cpEnd() {
  const st = cp.stroke;
  cp.stroke = null;
  const ed = st && st.blocks.size ? cpEdit(st.g, [...st.blocks].map(b => b.min)) : null;
  if (!ed) { cpDraw(); return; }
  bmApply(ed, null).then(cpDraw);
}
function cpSaveMine() { try { localStorage.setItem(CP_KEY, JSON.stringify(cp.mine)); } catch (e) { /* not kept */ } }
document.getElementById("build-paint-btn").addEventListener("click", () => {
  const p = document.getElementById("build-paint");
  p.hidden = !p.hidden;
  if (!p.hidden) { document.getElementById("build-zones").hidden = true; if (zp.mode) zpMode(zp.mode); }   // one painter at a time
  if (p.hidden && cp.mode) cpMode(cp.mode);
  cpDraw();
});
document.getElementById("bc-close").addEventListener("click", () => { document.getElementById("build-paint").hidden = true; if (cp.mode) cpMode(cp.mode); });
document.getElementById("bc-new").addEventListener("input", e => cpSet({ hsv: cpMask(e.target.value), hex: e.target.value, skin: document.getElementById("bc-skin").value }));
document.getElementById("bc-skin").addEventListener("change", e => {
  const br = cp.brush || { hsv: cpMask(document.getElementById("bc-new").value), hex: document.getElementById("bc-new").value };
  cpSet({ hsv: br.hsv, hex: br.hex, skin: e.target.value });
});
document.getElementById("bc-add").addEventListener("click", () => {
  if (!cp.brush) { document.getElementById("bc-note").textContent = "choose a colour first"; return; }
  if (!cp.mine.some(p => cpSame(p, cp.brush))) { cp.mine.push({ hsv: cp.brush.hsv, hex: cp.brush.hex, skin: cp.brush.skin }); cpSaveMine(); }
  cpDraw();
});
document.getElementById("bc-forget").addEventListener("click", () => { cp.mine = cp.mine.filter(p => !cpSame(p, cp.brush)); cpSaveMine(); cpDraw(); });
document.getElementById("bc-pick").addEventListener("click", () => cpMode("pick"));
document.getElementById("bc-paint").addEventListener("click", () => {
  if (!cp.brush && cp.mode !== "brush") { document.getElementById("bc-note").textContent = "choose a colour first"; return; }
  cpMode("brush");
});
document.getElementById("bc-selection").addEventListener("click", () => {
  if (!bm.sels.length) { document.getElementById("bc-note").textContent = "nothing is selected"; return; }
  const ed = cpEdit(bm.sels[0].g, bm.sels.map(x => x.b.min));
  if (ed) bmApply(ed, { g: bm.sels[0].g, ats: bm.sels.map(x => x.b.min) }).then(cpDraw);
});
{                                            // a stroke: left button down over the view, with the brush out
  let painting = false;
  canvas.addEventListener("pointerdown", e => {
    if (!bm.on || cp.mode !== "brush" || e.button !== 0 || bm.busy) return;
    if (e.altKey) { cpTake(bmPick(e)); return; }
    painting = true;
    controls.enabled = false;                // the drag paints; it doesn't orbit
    cpStroke(e, true);
  }, true);
  canvas.addEventListener("pointermove", e => { if (painting) cpStroke(e, false); });
  window.addEventListener("pointerup", () => {
    if (!painting) return;
    painting = false;
    controls.enabled = true;
    cpEnd();
  });
}
window.__bm.paint = { state: cp, mode: cpMode, set: cpSet, take: cpTake, mask: cpMask, edit: cpEdit, draw: cpDraw };

// ---- mirrored editing (the owner, 2026-10-04): planes switched on and off and moved here; each edit made on the
// main grid is then made on its mirror images too (edit.py). The planes are drawn while the panel's switched on.
function bmMirrorDraw() {
  if (bm.mirrorHl) { scene.remove(bm.mirrorHl); bm.mirrorHl.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); bm.mirrorHl = null; }
  const g = bm.grids[0];
  const on = "xyz".split("").filter(a => bm.mirror[a].on && bm.mirror[a].at !== null);
  document.getElementById("build-mirror-btn").setAttribute("aria-pressed", String(on.length > 0));
  document.getElementById("build-mirror-btn").textContent = on.length ? "Mirror: " + on.join("").toUpperCase() : "Mirror";
  if (!bm.on || !g || !on.length) { wakeRender(); return; }
  const cells = g.blocks.flatMap(b => b.cells);
  const lo = [0, 1, 2].map(i => Math.min(...cells.map(c => c[i])) - 1.5), hi = [0, 1, 2].map(i => Math.max(...cells.map(c => c[i])) + 1.5);
  const grp = new THREE.Group();
  const col = { x: 0xff6a5a, y: 0x6fcf6f, z: 0x6fa6e6 };
  for (const a of on) {
    const i = "xyz".indexOf(a), [j, k] = [0, 1, 2].filter(n => n !== i);
    const at = bm.mirror[a].at;
    const pt = (u, v) => { const p = [0, 0, 0]; p[i] = at; p[j] = u; p[k] = v; return new THREE.Vector3(p[0] * g.size, p[1] * g.size, p[2] * g.size); };
    const ps = [pt(lo[j], lo[k]), pt(hi[j], lo[k]), pt(hi[j], hi[k]), pt(lo[j], hi[k])];
    const geo = new THREE.BufferGeometry().setFromPoints([ps[0], ps[1], ps[2], ps[0], ps[2], ps[3]]);
    grp.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: col[a], transparent: true, opacity: 0.12, side: THREE.DoubleSide, depthWrite: false })));
    grp.add(new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(ps), new THREE.LineBasicMaterial({ color: col[a] })));
  }
  grp.matrixAutoUpdate = false;
  grp.matrix.copy(gridMat(Object.assign({}, g, { size: 1 })));
  grp.renderOrder = 4;
  scene.add(grp);
  bm.mirrorHl = grp;
  wakeRender();
}
function bmMirrorMiddle(only) {              // each plane (or those not placed yet) through the middle of the main grid
  const g = bm.grids[0];
  if (!g) return;
  const cells = g.blocks.flatMap(b => b.cells);
  "xyz".split("").forEach((a, i) => {
    if (only && bm.mirror[a].at !== null) return;
    bm.mirror[a].at = (Math.min(...cells.map(c => c[i])) + Math.max(...cells.map(c => c[i]))) / 2;
  });
}
function bmMirrorUI() {
  for (const a of "xyz") {
    document.getElementById("bmi-on-" + a).checked = bm.mirror[a].on;
    document.getElementById("bmi-at-" + a).value = bm.mirror[a].at === null ? "" : String(bm.mirror[a].at);
  }
  bmMirrorDraw();
}
document.getElementById("build-mirror-btn").addEventListener("click", () => {
  const p = document.getElementById("build-mirror");
  p.hidden = !p.hidden;
  if (!p.hidden) { bmMirrorFromDesign(true); bmMirrorMiddle(true); bmMirrorUI(); }
});
// the design's mirroring, one hypothesis an axis: the owner's saved setting (corrections "mirror") where there is one,
// else the analysis's mirroring pass
function bmMirrorHyps() {
  const all = ((shownAnalysis && shownAnalysis.report && shownAnalysis.report.hypotheses) || [])
    .filter(h => h.kind === "mirror" && h.value && h.value.view && "xyz".includes(h.value.view.axis));
  return all.filter(h => h.by === "owner" || !("corrected" in h));
}
function bmMirrorFromDesign(only) {         // the panel's planes from the design's mirroring (only: those not placed yet)
  const g = bm.grids[0], got = [];
  if (!g) return got;
  for (const h of bmMirrorHyps()) {
    const a = h.value.view.axis;
    if (only && bm.mirror[a].at !== null) continue;
    bm.mirror[a].at = Math.round(h.value.view.at / g.size * 2) / 2;
    bm.mirror[a].on = h.by === "owner" ? !!h.value.on : !!h.value.mirrored;
    got.push(`${a.toUpperCase()} at ${bm.mirror[a].at} (` + (h.by === "owner" ? "yours" : `${Math.round(h.confidence * 100)}% mirrored`) +
      (bm.mirror[a].on ? ", on)" : ", off)"));
  }
  return got;
}
async function bmMirrorSave(clear) {        // the panel as the design's mirroring (clear: the saved settings taken back)
  const note = document.getElementById("bmi-note"), g = bm.grids[0];
  const hs = bmMirrorHyps().filter(h => h.by !== "owner" || clear);
  const pass = ((shownAnalysis && shownAnalysis.report && shownAnalysis.report.hypotheses) || [])
    .filter(h => h.kind === "mirror" && h.by !== "owner" && h.value && h.value.view);
  if (!currentSrc || !g || !pass.length) { note.textContent = "analyse the ship first (View): the axes come from the analysis"; return; }
  note.textContent = clear ? "taking the saved mirroring back ..." : "saving the design's mirroring ...";
  const said = [];
  try {
    for (const h of pass) {
      const a = h.value.view.axis, m = bm.mirror[a];
      // the panel's plane is in cells along the scene's axis; the setting's in cells along the main grid's own axis
      // (the same unless the main grid lies offset or turned in the scene: the pass's plane maps one to the other)
      const plane = m.at === null ? null : m.at - h.value.view.at / g.size + h.value.plane;
      const value = clear ? null : plane === null ? null : { plane, on: !!m.on };
      if (!clear && value === null) continue;
      const r = await (await fetch("/api/corrections", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ src: currentSrc, kind: "mirror", subject: h.subject, value }) })).json();
      if (r.error) { note.textContent = r.error; return; }
      said.push(clear ? a.toUpperCase() : `${a.toUpperCase()} ${m.on ? "on" : "off"} at ${m.at}`);
    }
    analysisCache.delete(viewKey || currentSrc);
    await analyse(true);
    if (clear) { for (const a of "xyz") bm.mirror[a].at = null; bmMirrorFromDesign(false); bmMirrorMiddle(true); bmMirrorUI(); }
    note.textContent = clear ? "the design's mirroring is the analysis's again (" + said.join(", ") + ")"
      : "saved as the design's mirroring: " + said.join(", ") + "; builds pair across the left-right plane when it's on";
  } catch (e) { note.textContent = "failed: " + e.message; }
}
document.getElementById("bmi-save").addEventListener("click", () => bmMirrorSave(false));
document.getElementById("bmi-reset").addEventListener("click", () => bmMirrorSave(true));
document.getElementById("bmi-close").addEventListener("click", () => { document.getElementById("build-mirror").hidden = true; });
for (const a of "xyz") {
  document.getElementById("bmi-on-" + a).addEventListener("change", e => { bm.mirror[a].on = e.target.checked; bmMirrorDraw(); });
  document.getElementById("bmi-at-" + a).addEventListener("change", e => {
    const v = Math.round(+e.target.value * 2) / 2;       // a whole cell or between two
    bm.mirror[a].at = Number.isFinite(v) ? v : null;
    bmMirrorUI();
  });
}
document.getElementById("bmi-middle").addEventListener("click", () => { bmMirrorMiddle(false); bmMirrorUI(); document.getElementById("bmi-note").textContent = "each plane through the middle of the grid"; });
document.getElementById("bmi-analysis").addEventListener("click", () => {
  // the design's mirroring: the owner's saved settings, else the analysis's mirroring pass (per axis, the plane the
  // hull's skin mirrors best across; metres in the scene's frame)
  const note = document.getElementById("bmi-note");
  const got = bmMirrorFromDesign(false);
  note.textContent = got.length ? "the design's mirroring: " + got.join("; ") : "no mirror planes: analyse the ship first (View)";
  bmMirrorUI();
});

// build settings: movement relative to, ghost colours, key bindings
function bmSettingsUI() {
  document.getElementById("bs-relative").value = buildSet.relative;
  document.getElementById("bs-palette").value = buildSet.palette;
  const host = document.getElementById("bs-keys");
  host.innerHTML = "";
  for (const [a, label] of KEY_ACTIONS) {
    const row = document.createElement("div");
    row.className = "knob";
    row.innerHTML = `<label>${label}</label><button type="button">${buildSet.keys[a]}</button>`;
    const btn = row.querySelector("button");
    btn.addEventListener("click", () => {
      btn.textContent = "press a key ...";
      const take = ev => {
        ev.preventDefault(); ev.stopPropagation();
        if (ev.code !== "Escape") { buildSet.keys[a] = ev.code; saveBuildSet(); }
        window.removeEventListener("keydown", take, true);
        bmSettingsUI();
      };
      window.addEventListener("keydown", take, true);
    });
    host.appendChild(row);
  }
}
document.getElementById("build-settings-btn").addEventListener("click", () => {
  const p = document.getElementById("build-settings");
  p.hidden = !p.hidden;
  if (!p.hidden) bmSettingsUI();
});
document.getElementById("bs-close").addEventListener("click", () => { document.getElementById("build-settings").hidden = true; });
document.getElementById("bs-relative").addEventListener("change", e => { buildSet.relative = e.target.value; saveBuildSet(); });
document.getElementById("bs-palette").addEventListener("change", e => { buildSet.palette = e.target.value; saveBuildSet(); });
document.getElementById("bs-reset").addEventListener("click", () => {
  buildSet.keys = Object.fromEntries(KEY_ACTIONS.map(([a, , k]) => [a, k])); saveBuildSet(); bmSettingsUI();
});


// ---- build mode, part 2: placing. A block type chosen from the build menu shows a ghost on the face under the
// pointer: the valid colour where it touches the grid and its cells are free, the invalid one otherwise; a click
// places it (an "add" edit), the rotation keys turn it, Esc or a right-click puts the type away.
const GHOST = { default: [0x3fd06a, 0xe0483e], cb: [0x3b8ee6, 0xf08a24], cb2: [0xffffff, 0xd040c8] };
const bp = { key: null, size: null, fwd: "Forward", up: "Up", ghost: null, target: null, cat: [] };
async function bmMenu() {
  const g = bm.grids[0];
  const size = g && g.size < 1 ? "Small" : "Large";
  bp.catSize = size;
  bp.cat = await (await fetch("/api/catalogue?size=" + size)).json();
  bmMenuList();
}
function bmMenuList() {
  // every word must match somewhere: the game's name, the family, the internal name (its words split: LargeBlock ...)
  const words = document.getElementById("bmenu-find").value.toLowerCase().split(/\s+/).filter(Boolean);
  const q = words.length;
  const host = document.getElementById("bmenu-list");
  host.innerHTML = "";
  const fam = {};
  for (const x of bp.cat) {
    x.hay ||= [x.label || "", x.family, x.key, x.key.replace(/([a-z0-9])([A-Z])/g, "$1 $2"), bp.catSize + " grid",
      x.dlcs.length ? "dlc " + x.dlcs.join(" ") : ""].join(" ").toLowerCase();
    if (words.every(w => x.hay.includes(w))) (fam[x.family] ||= []).push(x);
  }
  for (const [f, xs] of Object.entries(fam)) {
    const det = document.createElement("details");
    det.open = !!q;
    det.innerHTML = `<summary>${f} (${xs.length})</summary>`;
    for (const x of xs) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = (x.label || x.name || x.key) + (x.size.join("") !== "111" ? ` (${x.size.join("×")})` : "") + (x.dlcs.length ? " · DLC" : "");
      if (x.label) b.appendChild(Object.assign(document.createElement("small"), { textContent: "  " + (x.name || x.key) }));
      b.dataset.key = x.key;
      b.title = x.key;
      b.setAttribute("aria-pressed", String(bp.key === x.key));
      b.addEventListener("click", () => bmChoose(bp.key === x.key ? null : x));
      det.appendChild(b);
    }
    host.appendChild(det);
  }
}
function bmChoose(x) {
  bp.key = x ? x.key : null;
  bp.size = x ? x.size : null;
  bp.fwd = "Forward"; bp.up = "Up";
  document.getElementById("bmenu-sel").textContent = x ? "placing " + (x.label || x.name || x.key) : "no block chosen: clicks select";
  for (const b of document.querySelectorAll("#bmenu-list button")) b.setAttribute("aria-pressed", String(!!x && b.dataset.key === x.key));
  if (x) bmSelect(null);
  bmGhost(null);
}
document.getElementById("bmenu-find").addEventListener("input", bmMenuList);

function basisOf(fwd, up) {                  // the block's local axes in the grid: columns right, up, back (as the game)
  const f = DIRV[fwd], u = DIRV[up];
  const r = [f[1] * u[2] - f[2] * u[1], f[2] * u[0] - f[0] * u[2], f[0] * u[1] - f[1] * u[0]];   // f x u
  return [r, u, f.map(x => -x)];
}
function extentOf(size, fwd, up) {           // the block's footprint along the grid's axes
  const [r, u, b] = basisOf(fwd, up);
  return [0, 1, 2].map(i => Math.abs(r[i]) * size[0] + Math.abs(u[i]) * size[1] + Math.abs(b[i]) * size[2]);
}
function bmTarget(e) {                       // where the chosen block would go: {g, min, cells, ok, like}
  const r = canvas.getBoundingClientRect();
  const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
  const ray = new THREE.Raycaster();
  ray.setFromCamera(ndc, camera);
  const meshes = design.children.filter(o => o.isInstancedMesh && o.visible && !o.userData.faded);
  const hit = seenHit(ray, meshes);
  if (!hit) return null;
  for (let gi = 0; gi < bm.grids.length; gi++) {
    const g = bm.grids[gi];
    const inv = gridMat(g).invert();
    const cellAt = d => {
      const p = hit.point.clone().addScaledVector(ray.ray.direction, d * g.size).applyMatrix4(inv).divideScalar(g.size);
      return [Math.round(p.x), Math.round(p.y), Math.round(p.z)];
    };
    const inC = cellAt(0.3), outC = cellAt(-0.3);
    const host = bm.cellOf[gi].get(inC.join(","));
    if (!host) continue;
    let n = outC.map((v, i) => v - inC[i]);
    if (Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]) !== 1) {         // a corner: the axis the ray came along
      const d = gridAxisOf(g, ray.ray.direction);
      n = d.map(x => -x);
    }
    const ext = extentOf(bp.size, bp.fwd, bp.up);
    const t = inC.map((v, i) => v + n[i]);
    const min = t.map((v, i) => n[i] < 0 ? v - (ext[i] - 1) : v);          // the block grows away from the face
    const cells = [];
    for (let i = 0; i < ext[0]; i++) for (let j = 0; j < ext[1]; j++) for (let k = 0; k < ext[2]; k++)
      cells.push([min[0] + i, min[1] + j, min[2] + k]);
    const free = cells.every(c => !bm.cellOf[gi].has(c.join(",")));
    const sizeOk = (g.size < 1 ? "Small" : "Large") === bp.catSize;      // a block fits a grid of its own size
    return { g: gi, min, cells, ok: free && sizeOk, why: !sizeOk ? "it's a " + bp.catSize.toLowerCase() +
      "-grid block on a grid of the other size" : !free ? "it overlaps a block" : "", like: host.min, ext };
  }
  return null;
}
// A ghost as the block's own model (the owner's carry-over: block-model ghosts): its mesh in the ghost's colour,
// turned as the block would stand (columns Right, Up, Backward: blueprint.block_basis), to add to a group placed at
// the block's centre. null while the mesh isn't loaded: it's fetched, and `again` redraws the ghost when it's in
// (the box stands in meanwhile, and for a block with no model).
const ghostAsked = new Set();
function ghostModel(key, fwd, up, colour, again) {
  const geo = meshCache.get(key + "|" + detail);
  if (!geo) {
    if (!ghostAsked.has(key + "|" + detail)) {
      ghostAsked.add(key + "|" + detail);
      fetchMeshes([key]).then(() => { if (meshCache.has(key + "|" + detail)) again(); }).catch(() => { /* the box stays */ });
    }
    return null;
  }
  const f = DIRV[fwd] || DIRV.Forward, u = DIRV[up] || DIRV.Up;
  const r = [f[1] * u[2] - f[2] * u[1], f[2] * u[0] - f[0] * u[2], f[0] * u[1] - f[1] * u[0]];
  const m = new THREE.Mesh(geo, new THREE.MeshLambertMaterial({ color: colour, emissive: colour, emissiveIntensity: 0.45, transparent: true, opacity: 0.6, depthWrite: false, side: THREE.DoubleSide }));
  m.userData.shared = true;                  // the geometry is the scene's own: not disposed with the ghost
  m.matrixAutoUpdate = false;
  m.matrix.makeBasis(new THREE.Vector3(...r), new THREE.Vector3(...u), new THREE.Vector3(-f[0], -f[1], -f[2]));
  return m;
}
function ghostDrop(grp) {
  scene.remove(grp);
  grp.traverse(o => { if (!o.userData.shared) o.geometry?.dispose(); o.material?.dispose(); });
}
function bmGhost(t) {
  if (bp.ghost) { ghostDrop(bp.ghost); bp.ghost = null; }
  bp.target = t;
  wakeRender();
  if (!t) return;
  const g = bm.grids[t.g], S = g.size;
  const colour = (GHOST[buildSet.palette] || GHOST.default)[t.ok ? 0 : 1];
  const geo = new THREE.BoxGeometry(...t.ext.map(v => v * S * 0.98));
  const grp = new THREE.Group();
  const model = ghostModel(bp.key, bp.fwd, bp.up, colour, () => { if (bp.target === t) bmGhost(t); });
  if (model) grp.add(model);                 // the block itself; its cells' box in outline
  else grp.add(new THREE.Mesh(geo, new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.4, depthWrite: false })));
  grp.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: colour, transparent: true, opacity: model ? 0.5 : 1 })));
  // its facing: a short line out of its front face (Forward)
  const f = DIRV[bp.fwd];
  const centre = t.min.map((v, i) => (v + (t.ext[i] - 1) / 2) * S);
  const arrow = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0),
    new THREE.Vector3(...f.map((x, i) => x * (t.ext[i] / 2 + 0.4) * S))]);
  grp.add(new THREE.Line(arrow, new THREE.LineBasicMaterial({ color: colour })));
  grp.matrixAutoUpdate = false;
  grp.matrix.copy(gridMat(g)).multiply(new THREE.Matrix4().makeTranslation(centre[0], centre[1], centre[2]));
  grp.renderOrder = 6;
  scene.add(grp);
  bp.ghost = grp;
}
// Room select (plan Step 3): with Rooms on, a click inside a room selects it: the open air reached from the cell
// before the face clicked (walls.room on the server, as the wall mover reads a room), drawn over the view, with what
// stands in it, its doors, its walls a side and the zones painted in it. From there: its blocks or doors as a group
// selection, the room painted as a zone, its zones released.
// next: where the selected room is going (a slide under way: the re-read after it looks there); token: the latest
// re-read wins (an earlier one answering late must not put the selection back where the room was)
const rm = { on: false, sel: null, hl: null, next: null, token: 0 };
function rmDraw() {
  if (rm.hl) { scene.remove(rm.hl); rm.hl.traverse(o => { o.geometry?.dispose(); o.material?.dispose(); }); rm.hl = null; }
  const r = rm.sel, body = document.getElementById("br2-body");
  for (const id of ["br2-blocks", "br2-doors", "br2-zone", "br2-release", "br2-anchor", "br2-unanchor", "br2-reads", "br2-open", "br2-wallzones"]) document.getElementById(id).disabled = !r;
  for (const b of document.querySelectorAll("#br2-slide button")) b.disabled = !r;
  document.getElementById("build-room-btn").setAttribute("aria-pressed", String(rm.on));
  canvas.style.cursor = rm.on ? "crosshair" : (zp.mode || cp.mode ? "crosshair" : "");
  if (!r || !bm.on || !bm.grids[r.grid]) {
    document.getElementById("br2-title").textContent = "Room";
    body.innerHTML = '<p class="note">Click a floor, wall or block face inside a room.</p>';
    wakeRender();
    return;
  }
  const g = bm.grids[r.grid], S = g.size, zones = Object.entries(r.zones || {});
  document.getElementById("br2-title").textContent = zones.length === 1 ? "Room: " + zones[0][0] : "Room";
  const kinds = new Map();
  for (const b of r.blocks) { const k = b.key.split("/")[1] || b.key.split("/")[0]; kinds.set(k, (kinds.get(k) || 0) + 1); }
  const esc = t => String(t).replace(/[&<>]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[ch]));
  body.innerHTML = `<p>${r.cells.length} open cell${r.cells.length === 1 ? "" : "s"}, ${r.size.join(" × ")} cells across (${r.size.map(v => (v * S).toFixed(1)).join(" × ")} m)</p>` +
    `<p>${r.blocks.length} block${r.blocks.length === 1 ? "" : "s"} standing in it` + (kinds.size ? ": " + esc([...kinds].sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, n]) => (n > 1 ? n + " × " : "") + k).join(", ")) + (kinds.size > 8 ? ", ..." : "") : "") + `</p>` +
    `<p>${r.doors.length} door${r.doors.length === 1 ? "" : "s"}` + (r.doors.length ? ": " + esc(r.doors.map(d => d.name || d.key.split("/")[1] || "Door").slice(0, 6).join(", ")) : " (closed off: no way in)") + `</p>` +
    `<p>Wall faces: ${esc(Object.entries(r.walls).map(([k, n]) => k + " " + n).join(", "))}</p>` +
    (() => {
      const mine = [...r.blocks, ...r.doors], held = mine.filter(b => bm.manual && bm.manual.has(r.grid + ":" + b.min.join(","))).length;
      return `<p>Anchors: ${held} of its ${mine.length} blocks and doors are hand-placed anchors` + (held ? " (a regeneration keeps them)" : "") + `</p>`;
    })() +
    (r.reads ? `<p>The analysis reads it as: ${r.reads.length ? esc(r.reads.map(x => `${x.label} (room ${x.room}, deck ${x.deck}): ${x.cells} of its ${x.of} cells`).join("; ")) : "nothing"}` +
      (r.unread ? `; ${r.unread} cell${r.unread === 1 ? "" : "s"} in no room of its` : "") + `</p>` : r.reads_error ? `<p>The analysis failed: ${esc(r.reads_error)}</p>` : "") +
    `<p>${zones.length ? "Painted: " + esc(zones.map(([k, n]) => `${k} ${n}`).join(", ")) + (zones.reduce((t, z) => t + z[1], 0) < r.cells.length ? " (part of it)" : "") : "No zone painted on it"}</p>`;
  const im = new THREE.InstancedMesh(new THREE.BoxGeometry(S * 0.9, S * 0.9, S * 0.9),
    new THREE.MeshBasicMaterial({ color: 0x4aa3ff, transparent: true, opacity: 0.22, depthWrite: false }), r.cells.length);
  const M = gridMat(g), m4 = new THREE.Matrix4();
  r.cells.forEach((c, i) => im.setMatrixAt(i, m4.copy(M).multiply(new THREE.Matrix4().makeTranslation(c[0] * S, c[1] * S, c[2] * S))));
  im.instanceMatrix.needsUpdate = true;
  im.renderOrder = 4;
  rm.hl = new THREE.Group().add(im);
  scene.add(rm.hl);
  wakeRender();
}
async function rmFetch(g, cell, analysis, quiet) {   // quiet: a re-read after an edit (the edit's own words stay in the status)
  const st = document.getElementById("build-status");
  const token = ++rm.token;
  try {
    if (analysis) st.textContent = "analysing ...";
    const r = await (await fetch(`/api/room?src=${encodeURIComponent(bm.src)}&grid=${g}&cell=${cell.join(",")}${analysis ? "&analysis=1" : ""}`)).json();
    if (token !== rm.token) return rm.sel;                 // a later read is under way: this one is out of date
    rm.next = null;
    if (r.error) { rm.sel = null; st.textContent = "no room there: " + r.error; }
    else { rm.sel = r; if (!quiet) st.textContent = `room selected: ${r.cells.length} cells`; }
  } catch (err) { rm.sel = null; st.textContent = "failed: " + err.message; }
  rmDraw();
  return rm.sel;
}
function rmSet(on) {
  rm.on = !!on;
  if (rm.on) { if (zp.mode) zpMode(zp.mode); if (cp.mode) cpMode(cp.mode); if (bp.key) bmChoose(null); if (pp.on) ppSet(false); }
  else rm.sel = null;
  const p = document.getElementById("build-room");
  p.hidden = !rm.on;
  const sel = document.getElementById("br2-label");
  if (!sel.options.length) for (const k of Object.keys(ROOM_COLOURS).sort()) sel.appendChild(Object.assign(document.createElement("option"), { value: k, textContent: k }));
  rmDraw();
}
function rmPick(rows) {                      // those blocks as the selection (the room's tool is put down: clicks select again)
  const g = rm.sel.grid, seen = new Set();
  const list = rows.map(r => bm.cellOf[g].get(r.min.join(","))).filter(b => b && !seen.has(b) && seen.add(b)).map(b => ({ g, b }));
  rm.on = false;
  rmDraw();
  bmSelectMany(list);
}
document.getElementById("build-room-btn").addEventListener("click", () => rmSet(!rm.on));
document.getElementById("br2-close").addEventListener("click", () => rmSet(false));
document.getElementById("br2-blocks").addEventListener("click", () => { if (rm.sel && rm.sel.blocks.length) rmPick(rm.sel.blocks); });
document.getElementById("br2-doors").addEventListener("click", () => { if (rm.sel && rm.sel.doors.length) rmPick(rm.sel.doors); });
document.getElementById("br2-zone").addEventListener("click", () => {
  if (rm.sel) bmApply({ op: "zone", grid: rm.sel.grid, cells: rm.sel.cells, label: document.getElementById("br2-label").value }, null).then(zpDraw);
});
document.getElementById("br2-release").addEventListener("click", () => {
  if (rm.sel) bmApply({ op: "zone", grid: rm.sel.grid, cells: rm.sel.cells, label: null }, null).then(zpDraw);
});
function rmSlide(dir) {                      // the room slid a cell: forward, back, left, right, up or down
  const r = rm.sel;
  if (!r || bm.busy) return;
  const { forward: F, up: U, right: Rt } = bmAxes(bm.grids[r.grid]);
  const by = { F, B: F.map(x => -x), R: Rt, L: Rt.map(x => -x), U, D: U.map(x => -x) }[dir];
  const was = (rm.next || r).seed, n = bm.edits.length;
  rm.next = { grid: r.grid, seed: was.map((x, i) => x + by[i]) };   // (the selection follows the room: bmLoadBlocks reads it there)
  return bmApply({ op: "slide", grid: r.grid, room: was, by }, null).then(() => {
    if (bm.edits.length === n) rm.next = null;             // refused: it's where it was
  });
}
for (const b of document.querySelectorAll("#br2-slide button")) b.addEventListener("click", () => rmSlide(b.dataset.dir));
// Layout rules as knobs (plan Step 3): the ship as edited checked against its source's layout (layout.py: each kind
// and the decks the design keeps it on). A warning's fix is a knob (kind=deck, kind=any), kept in this browser for
// that source; nothing is blocked.
const LAYOUT_KEY = "se-gen-layout-allow";
function layoutAllow(set) {
  let all = {};
  try { all = JSON.parse(localStorage.getItem(LAYOUT_KEY) || "{}"); } catch (e) { all = {}; }
  if (set) { all[bm.base] = set; try { localStorage.setItem(LAYOUT_KEY, JSON.stringify(all)); } catch (e) { /* not kept */ } }
  return all[bm.base] || [];
}
async function layoutCheck() {
  const note = document.getElementById("br2-layout-note"), list = document.getElementById("br2-layout-list");
  note.textContent = "analysing ...";
  list.innerHTML = "";
  let r;
  try {
    r = await (await fetch(`/api/layout?src=${encodeURIComponent(bm.src)}&base=${encodeURIComponent(bm.base)}&allow=${encodeURIComponent(layoutAllow().join(","))}`)).json();
  } catch (err) { note.textContent = "failed: " + err.message; return null; }
  if (r.error) { note.textContent = r.error; return null; }
  const kinds = Object.keys(r.rules).length, knobs = layoutAllow();
  note.textContent = r.warnings.length ? `${r.warnings.length} against the layout` : `fits the layout (${kinds} kind${kinds === 1 ? "" : "s"} with a rule)`;
  for (const w of r.warnings) {
    const row = document.createElement("div");
    row.className = "note";
    row.style.margin = "4px 0";
    row.textContent = "⚠ " + w.text + " ";
    for (const f of w.fixes) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = f.label;
      b.addEventListener("click", () => { layoutAllow([...new Set([...layoutAllow(), f.allow])]); layoutCheck(); });
      row.appendChild(b);
    }
    list.appendChild(row);
  }
  if (knobs.length) {
    const row = document.createElement("div");
    row.className = "note";
    row.style.margin = "4px 0";
    row.textContent = "Your knobs: " + knobs.join(", ") + " ";
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = "Reset";
    b.addEventListener("click", () => { layoutAllow([]); layoutCheck(); });
    row.appendChild(b);
    list.appendChild(row);
  }
  return r;
}
document.getElementById("br2-layout").addEventListener("click", layoutCheck);
async function layoutSort() {                // Auto-sort layout: the moves come back as edits, applied as one step each
  const note = document.getElementById("br2-layout-note"), list = document.getElementById("br2-layout-list");
  if (bm.busy) return null;
  note.textContent = "sorting ...";
  list.innerHTML = "";
  let r;
  try {
    r = await (await fetch("/api/autosort", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ src: bm.src, base: bm.base, allow: layoutAllow() }) })).json();
  } catch (err) { note.textContent = "failed: " + err.message; return null; }
  if (r.error) { note.textContent = r.error; return null; }
  if (r.edits.length) await bmApply(r.edits, null);
  await layoutCheck();
  const say = (t, mark) => { const d = document.createElement("div"); d.className = "note"; d.style.margin = "4px 0"; d.textContent = mark + " " + t; list.insertBefore(d, list.firstChild); };
  for (const t of r.left.slice().reverse()) say(t, "✗ not moved:");
  for (const t of r.moved.slice().reverse()) say(t, "✓");
  if (!r.before) note.textContent = "nothing stands against the layout";
  return r;
}
document.getElementById("br2-autosort").addEventListener("click", layoutSort);
function rmAnchor(on) {
  const r = rm.sel;
  if (!r) return;
  const ats = [...r.blocks, ...r.doors].map(b => b.min);
  if (!ats.length) { document.getElementById("build-status").textContent = "the room has no blocks or doors to anchor"; return; }
  return bmApply({ op: "anchor", grid: r.grid, ats, on }, null);
}
document.getElementById("br2-open").addEventListener("click", () => {
  if (rm.sel) bmApply({ op: "open", grid: rm.sel.grid, room: rm.sel.seed }, null);
});
document.getElementById("br2-wallzones").addEventListener("click", () => {
  const r = rm.sel;
  if (!r) return;
  const mine = new Set(r.cells.map(c => c.join(","))), painted = zpPainted(), cells = [];
  for (const [k] of painted) { const [g, c] = k.split(":"); if (+g === r.grid && mine.has(c)) cells.push(c.split(",").map(Number)); }
  if (!cells.length) { document.getElementById("build-status").textContent = "no zone is painted in this room"; return; }
  if (cells.length === r.cells.length) { document.getElementById("build-status").textContent = "its zone fills the room: it is a closed room already"; return; }
  // (zones of different labels that touch are walled in as one: paint a gap between them first to part them)
  bmApply({ op: "enclose", grid: r.grid, cells }, null).then(zpDraw);
});
document.getElementById("br2-anchor").addEventListener("click", () => rmAnchor(true));
document.getElementById("br2-unanchor").addEventListener("click", () => rmAnchor(false));
document.getElementById("br2-reads").addEventListener("click", () => { if (rm.sel) rmFetch(rm.sel.grid, rm.sel.seed, true); });
window.__bm.layout = { check: layoutCheck, allow: layoutAllow, sort: () => layoutSort(), request: layoutRequest };
window.__bm.room = { state: rm, set: rmSet, fetch: rmFetch, slide: rmSlide };
// Rooms that move, the first slice (the owner, 2026-11-16): the selected wall piece's whole wall moved a cell, away
// from the camera or toward it. The room is the open cell beside the piece on the camera's side (the grid axis the
// view runs along most, then the others); edit.py "wall" and walls.py do the rest.
function isWallPiece(key) {
  const [t, sub] = key.split("/");
  return isFill(key) || (t === "CubeBlock" && sub.includes("Window")) || ["Door", "AdvancedDoor", "AirtightSlideDoor", "AirtightHangarDoor"].includes(t);
}
function bmWallEdit(by) {                    // the wall edit for the selection: {edit, to} or {why}
  const s = bm.sel;
  if (!s || bm.sels.length !== 1) return { why: "select one piece of the wall" };
  const g = bm.grids[s.g], R = g.R;
  const v = new THREE.Vector3();
  camera.getWorldDirection(v);
  const loc = [0, 1, 2].map(j => R[0][j] * v.x + R[1][j] * v.y + R[2][j] * v.z);
  const order = [0, 1, 2].sort((a, b) => Math.abs(loc[b]) - Math.abs(loc[a]));
  for (const cell of s.b.cells) for (const k of order) for (const sg of [-(Math.sign(loc[k]) || 1), Math.sign(loc[k]) || 1]) {
    const room = cell.slice();
    room[k] += sg;                           // the camera's side first
    if (bm.cellOf[s.g].has(room.join(","))) continue;
    const to = s.b.min.slice();
    to[k] -= sg * by;
    return { edit: { op: "wall", grid: s.g, room, at: cell, by }, to };
  }
  return { why: "no open cell beside that piece: it isn't a room's wall" };
}
function bmWall(by) {
  const w = bmWallEdit(by);
  if (w.why) { document.getElementById("build-status").textContent = w.why; return; }
  return bmApply(w.edit, { g: w.edit.grid, at: w.to });
}
document.getElementById("pop-wall-out").addEventListener("click", () => bmWall(1));
document.getElementById("pop-wall-in").addEventListener("click", () => bmWall(-1));
window.__bm.wall = { edit: bmWallEdit, move: bmWall };
window.__bm.ghost = { bp, choose: bmChoose, target: bmTarget, draw: bmGhost };
canvas.addEventListener("pointermove", e => {
  if (bm.on && pp.on && !bm.busy && !e.buttons) { ppGhost(ppTarget(e)); return; }
  if (!bm.on || !bp.key || bm.busy || e.buttons) return;
  bmGhost(bmTarget(e));
});

// ---- pick and place (the owner, 2026-10-04): the selection picked up (G, or Move to ...), then a click where it
// goes: onto the face under the pointer, or with Shift into the block clicked. It may land on open space and on fill
// (armour, interior walls and floors: replaced); landing on a machine waits for rooms that move. edit.py "place"
// backfills where it came from.
// clip: the copied blocks (Ctrl+C, Ctrl+X: {src, g, ats, cells per block, keys}); paste: the pick-up is of the clip
const pp = { on: false, ghost: null, target: null, clip: null, paste: false };
function ppCopy(cut) {
  if (!bm.sels.length) return;
  const g = bm.sels[0].g;
  pp.clip = { src: bm.src, g, ats: bm.sels.map(x => x.b.min), blocks: bm.sels.map(x => ({ cells: x.b.cells, key: x.b.key, fwd: x.b.fwd, up: x.b.up })) };
  const n = bm.sels.length;
  document.getElementById("build-status").textContent = `${n} block${n === 1 ? "" : "s"} ${cut ? "cut" : "copied"}: Ctrl+V to paste`;
  if (cut) bmApply(n > 1 ? { op: "remove", grid: g, ats: pp.clip.ats } : { op: "remove", grid: g, at: pp.clip.ats[0] }, null);
}
function ppPaste() {
  if (!pp.clip || bp.key) return;
  if (pp.clip.g >= bm.grids.length) { document.getElementById("build-status").textContent = "the copy is from a sub-grid this ship doesn't have"; return; }
  pp.on = true; pp.paste = true;
  ppGhost(null);
  document.getElementById("build-status").textContent = "paste: click a face to put the copy there (Shift: into the block clicked), Esc to cancel";
}
const isFill = key => { const [t, sub] = key.split("/"); return t === "CubeBlock" && (/Armor|InteriorWall/.test(sub) || /^(Large|Small)BlockFloor/.test(sub)); };
function ppSet(on) {
  pp.paste = false;
  pp.on = !!on && bm.sels.length > 0 && !bp.key;
  ppGhost(null);
  document.getElementById("pop-place").setAttribute("aria-pressed", String(pp.on));
  if (pp.on) document.getElementById("build-status").textContent = "pick and place: click a face to put the selection there (Shift: into the block clicked), Esc to cancel";
}
function ppTarget(e) {                       // where the selection would land: {g, by, boxes, ok, why}
  const s = bm.sel;
  if (!s && !pp.paste) return null;
  const r = canvas.getBoundingClientRect();
  const ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
  const meshes = design.children.filter(o => o.isInstancedMesh && o.visible && !o.userData.faded);
  const hit = seenHit(ray, meshes);
  if (!hit) return null;
  const gi = pp.paste ? pp.clip.g : s.g, g = bm.grids[gi], inv = gridMat(g).invert();
  const group = pp.paste ? pp.clip.blocks : bm.sels.map(x => x.b);       // what's carried: the copy, or the selection
  const cellAt = d => {
    const p = hit.point.clone().addScaledVector(ray.ray.direction, d * g.size).applyMatrix4(inv).divideScalar(g.size);
    return [Math.round(p.x), Math.round(p.y), Math.round(p.z)];
  };
  const inC = cellAt(0.3), outC = cellAt(-0.3);
  if (!bm.cellOf[gi].has(inC.join(","))) return null;
  let n = outC.map((v, i) => v - inC[i]);
  if (Math.abs(n[0]) + Math.abs(n[1]) + Math.abs(n[2]) !== 1) n = gridAxisOf(g, ray.ray.direction).map(x => -x);
  const mine = new Set(pp.paste ? [] : bm.sels.map(x => x.b));
  const cells = group.flatMap(b => b.cells);
  const lo = [0, 1, 2].map(i => Math.min(...cells.map(c => c[i]))), hi = [0, 1, 2].map(i => Math.max(...cells.map(c => c[i])));
  const ext = hi.map((v, i) => v - lo[i] + 1);
  // onto the face: the group's box grows away from it; into the block (Shift): it grows inward from the cell clicked
  const into = e.shiftKey;
  const t = into ? inC : inC.map((v, i) => v + n[i]);
  const min = t.map((v, i) => (into ? n[i] > 0 : n[i] < 0) ? v - (ext[i] - 1) : v);
  const by = min.map((v, i) => v - lo[i]);
  let why = "";
  if (!pp.paste && !by.some(v => v)) why = "it's there already";
  // a machine where it lands is displaced to a place of its own (edit.py _displace; the server refuses, saying why,
  // when it finds none), so it doesn't make the place invalid
  let displaces = "";
  for (const c of cells) {
    const o = bm.cellOf[gi].get(c.map((v, i) => v + by[i]).join(","));
    if (o && !mine.has(o) && !isFill(o.key)) { displaces = (o.name || o.key.split("/")[1]) + " moves to a place of its own"; break; }
  }
  return { g: gi, by, ok: !why, why, displaces, blocks: group, boxes: group.map(b => {
    const mn = [0, 1, 2].map(i => Math.min(...b.cells.map(c => c[i])) + by[i]), mx = [0, 1, 2].map(i => Math.max(...b.cells.map(c => c[i])) + by[i]);
    return [mn, mx];
  }) };
}
function ppGhost(t) {
  if (pp.ghost) { ghostDrop(pp.ghost); pp.ghost = null; }
  pp.target = t;
  wakeRender();
  if (!t) return;
  if (t.displaces) document.getElementById("build-status").textContent = "put down here: " + t.displaces;
  const g = bm.grids[t.g], S = g.size;
  const colour = (GHOST[buildSet.palette] || GHOST.default)[t.ok ? 0 : 1];
  const grp = new THREE.Group();
  const fill = new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.4, depthWrite: false });
  const line = new THREE.LineBasicMaterial({ color: colour });
  const many = t.boxes.length > 400;         // a very big group: boxes only
  t.boxes.forEach(([mn, mx], bi) => {
    const geo = new THREE.BoxGeometry(...mx.map((v, i) => (v - mn[i] + 1) * S * 0.98));
    const one = new THREE.Group();
    const b = (t.blocks || [])[bi];
    const model = b && b.fwd && !many ? ghostModel(b.key, b.fwd, b.up, colour, () => { if (pp.target === t) ppGhost(t); }) : null;
    if (model) one.add(model);
    else one.add(new THREE.Mesh(geo, fill));
    if (!model || t.boxes.length <= 40) one.add(new THREE.LineSegments(new THREE.EdgesGeometry(geo), line));
    one.matrixAutoUpdate = false;
    one.matrix.copy(gridMat(g)).multiply(new THREE.Matrix4().makeTranslation(...mn.map((v, i) => (v + mx[i]) / 2 * S)));
    grp.add(one);
  });
  grp.renderOrder = 6;
  scene.add(grp);
  pp.ghost = grp;
}
function ppDrop(e) {                         // a click while picked up: the place edit, the selection kept at its new cells
  const t = ppTarget(e);
  if (!t) return;
  if (!t.ok) { document.getElementById("build-status").textContent = "can't put it there: " + t.why; return; }
  if (pp.paste) {                            // the copy put down: selected, ready to move or turn
    const c = pp.clip;
    ppSet(false);
    bmApply({ op: "paste", grid: t.g, src: c.src, from: c.g, ats: c.ats, by: t.by },
      { g: t.g, ats: c.blocks.map(b => b.cells[0].map((v, i) => v + t.by[i])) });
    return;
  }
  const sels = bm.sels.slice();
  ppSet(false);
  const edit = sels.length > 1 ? { op: "place", grid: t.g, ats: sels.map(x => x.b.min), by: t.by } : { op: "place", grid: t.g, at: sels[0].b.min, by: t.by };
  bmApply(edit, { g: t.g, ats: sels.map(x => x.b.cells[0].map((c, i) => c + t.by[i])) });
}
document.getElementById("pop-place").addEventListener("click", () => ppSet(!pp.on));
window.__bm.place = { state: pp, set: ppSet, target: ppTarget, drop: ppDrop, copy: ppCopy, paste: ppPaste };
canvas.addEventListener("contextmenu", e => { if (bm.on && bp.key) { e.preventDefault(); bmChoose(null); } });


// ---- live mode (a second way to generate): each change to a target, a thruster pin or an added zone is applied to
// the ship on screen, as a step built from it (the server builds from the current blueprint: {live: true} skips the
// end-of-build checks); structural knobs (stretch, bay, fidelity, seed, block styles, placement rules) rebuild from
// the source with the whole panel. Validate checks and repairs the ship as it stands (validate.py), from the last
// validated one.
// Each step is kept (history: the ship and the panel before it), so Undo step takes the last one back.
const live = { on: false, cur: null, anchor: null, steps: 0, timer: null, history: [], panel: null, muted: false };
const STRUCTURAL = /^(stretch-|bay-by|fid|sf-|sfv-|sfo-|seed|style|dlc-|access|visibility)/;
function liveUI() {
  const v = document.getElementById("live-validate");
  v.hidden = !live.on;
  v.disabled = !live.steps;
  v.textContent = live.steps ? `Validate (${live.steps} step${live.steps > 1 ? "s" : ""} unchecked)` : "Validate";
  const u = document.getElementById("live-undo");
  u.hidden = !live.on;
  u.disabled = !live.history.length;
  u.textContent = live.history.length ? `Undo step (${live.history.length})` : "Undo step";
  document.getElementById("build").textContent = live.on ? "Rebuild from the source" : "Generate from source";
  document.getElementById("build").title = live.on
    ? "Live mode: build the whole ship again from the source with every setting in the panel, checked as a normal build"
    : "Build from the source with the targets and knobs set in the panel: a fresh chain, its generation 1";
  sharePublish("live");
}
function liveStart() {
  live.cur = buildSrc || designSrc;
  live.anchor = live.cur;
  live.steps = 0;
  live.history = [];
  try { live.panel = designSrc ? buildRequest() : null; } catch (e) { live.panel = null; }   // the panel as it stands
  liveUI();
}
async function liveUndo() {                  // the last step taken back: the ship before it, and the panel as it was
  if (!live.on || !live.history.length || document.getElementById("build").disabled) return;
  const h = live.history.pop();
  live.cur = h.cur; live.steps = h.steps; live.anchor = h.anchor;
  live.muted = true;                         // putting the panel back isn't a step
  clearTimeout(live.timer);
  try {
    if (h.panel) applySettings(h.panel);
    live.panel = h.panel;
    saveSession();
  } finally { setTimeout(() => { clearTimeout(live.timer); live.muted = false; }, 700); }
  const built = h.cur && h.cur !== designSrc;
  buildSrc = built ? h.cur : null;
  buildCount += 1;
  document.getElementById("view-switch").hidden = !built;
  await showBuild(built);
  liveUI();
  document.getElementById("build-status").textContent = "live: the last step undone" + (live.history.length ? "" : " (back at the start)");
}
document.getElementById("live-undo").addEventListener("click", liveUndo);
window.addEventListener("keydown", e => {
  if (!live.on || bm.on || !(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z" || e.shiftKey) return;
  if (e.target.closest && e.target.closest("input, select, textarea")) return;       // a field's own undo
  e.preventDefault();
  liveUndo();
});
document.getElementById("gen-mode").addEventListener("change", e => {
  live.on = e.target.value === "live";
  if (live.on) liveStart();
  liveUI();
  document.getElementById("build-status").textContent = live.on
    ? "live: changes to targets, thruster pins and added rooms apply to the ship shown; Validate checks it"
    : "all at once: set the knobs, then Generate";
});
function liveStep(delta) {                   // one change applied to the ship on screen
  if (!live.on || !designSrc || live.muted) return;
  if (!live.cur) liveStart();
  const base = buildRequest();
  const req = Object.assign({}, base, { src: live.cur, targets: delta.targets || {}, stretch: delta.stretch || null,
    grow: delta.grow || null, live: true, auto: [...new Set([...(base.auto || []), "most"])] });
  build(req);
}
function liveRowStep(tr) {                   // a target row changed: its wanted value, absolute, on the current ship
  const mode = tr.querySelector("select").value, n = parseFloat(tr.querySelector("input").value);
  if (isNaN(n)) return;
  const want = wantedOf(parseFloat(tr.dataset.value), mode, n);
  liveStep({ targets: { [tr.dataset.target]: "=" + (Number.isInteger(want) ? want : want.toPrecision(6)) } });
}
document.getElementById("build-controls").addEventListener("change", e => {
  if (!live.on || live.muted) return;
  const t = e.target;
  clearTimeout(live.timer);
  const tr = t.closest("#targets tbody tr");
  if (tr) { live.timer = setTimeout(() => liveRowStep(tr), 500); return; }
  const pin = t.closest("#thrust-table tbody tr");
  if (pin && t.matches("input") && t.value !== "") {
    const key = `thrusters.${pin.dataset.dir}.${t.dataset.type}`;
    live.timer = setTimeout(() => liveStep({ targets: { [key]: "=" + Math.max(0, parseInt(t.value) || 0) } }), 500);
    return;
  }
  if (STRUCTURAL.test(t.id || "") || t.closest("#style-layers, #dlc-list, #access-rules, #visibility-rules, #ceiling-rules, #stretch-zones")) {
    live.timer = setTimeout(() => build(buildRequest()), 900);    // structural: the whole ship again, from the source
  }
});
document.getElementById("live-validate").addEventListener("click", async () => {
  if (!live.on || !live.cur) return;
  const st = document.getElementById("build-status"), btn = document.getElementById("live-validate");
  btn.disabled = true;
  st.textContent = "validating the ship as it stands ...";
  let r;
  try {
    r = await (await fetch("/api/validate", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base: live.anchor, src: live.cur, source: designSrc }) })).json();
  } catch (e) { r = { error: String(e) }; }
  if (r.error) { showMsg("error", "Validation failed").appendChild(Object.assign(document.createElement("pre"), { textContent: r.error })); liveUI(); return; }
  const bad = r.checks.filter(c => (c.state || (c.ok ? "ok" : "problem")) === "problem").length;
  const box = showMsg(bad ? "warning" : "ok", bad ? `Validated: ${bad} problem${bad > 1 ? "s" : ""} left` : "Validated");
  for (const c of r.checks) {
    const state = c.state || (c.ok ? "ok" : "problem");
    const p = document.createElement("pre");
    p.textContent = { ok: "✓ ", fixed: "🔧 fixed · ", problem: "⚠ " }[state] + c.name + ": " + c.detail;
    box.appendChild(p);
  }
  if (r.repairs.length) {
    const e = await (await fetch("/api/edit", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ src: live.cur, edits: r.repairs }) })).json();
    if (!e.error) {
      live.cur = buildSrc = e.src;
      buildCount += 1;
      await showBuild(true);
      box.appendChild(Object.assign(document.createElement("p"), { className: "note",
        textContent: `${r.repairs.length} repair${r.repairs.length > 1 ? "s" : ""} applied to the ship.` }));
    }
  }
  live.anchor = live.cur;
  live.steps = 0;
  liveUI();
  st.textContent = bad ? "validated, with problems left (see the message)" : "validated";
});

// ---- Add zone: a room's kind, how it joins the ship, and its furnishings, as one step. All at once: the step joins
// the panel's settings and the ship is generated; live: it's applied to the ship on screen (and the panel keeps it,
// so a rebuild from the source has it too).
const ZONE_KITS = {                          // what a zone is furnished with by default (targets, counts)
  galley: [["kitchens", 1], ["food processors", 1]], farm: [["farm plots", 2], ["irrigation", 1], ["planters", 0]],
  quarters: [["beds", 2]], bathroom: [["bathrooms", 1]], medbay: [], office: [], lab: [], engineering: [], "cargo hold": [],
};
const zd = document.getElementById("zone-dialog");
function zdKit() {
  const host = document.getElementById("zd-kit");
  host.innerHTML = "";
  const kit = zoneKits()[document.getElementById("zd-kind").value] || [];
  if (!kit.length) host.innerHTML = '<p class="note">Nothing by default for this kind: add targets in the table afterwards.</p>';
  for (const [t, n] of kit) {
    if (!document.querySelector(`#targets tbody tr[data-target="${t}"]`)) continue;
    const row = document.createElement("div");
    row.className = "knob";
    row.innerHTML = `<label>${LABELS[t] || t}</label><input type="number" min="0" max="12" value="${n}" data-target="${t}">`;
    host.appendChild(row);
  }
}
function zdHow() {
  const airlock = document.getElementById("zd-kind").value === "airlock";
  const how = document.getElementById("zd-how");
  const cells = document.getElementById("zd-cells");
  if (airlock) {                              // an airlock is small: a compartment bolted on, or cut through the hull
    if (!how.dataset.was) { how.dataset.was = "1"; document.getElementById("zd-floor").value = 4; cells.value = 2; }
  } else delete how.dataset.was;
  cells.min = airlock ? 0 : 1;
  document.getElementById("zd-airlock").hidden = !airlock;
  document.getElementById("zd-airlock-auto").hidden = !airlock;
  const moulded = how.value === "moulded";
  document.getElementById("zd-airlock-note").hidden = !(airlock && moulded);
  document.getElementById("zd-rooms").closest(".knob").hidden = airlock;
  document.getElementById("zd-moulded").hidden = !moulded;
  document.getElementById("zd-bolted").hidden = moulded;
}
function zoneKits() { return designInfo?.zone_kits || ZONE_KITS; }    // the engine's list (furnish.ZONE_KITS)
document.getElementById("zd-kind").addEventListener("change", () => { zdKit(); zdHow(); });
document.getElementById("zd-how").addEventListener("change", zdHow);
document.getElementById("add-zone").addEventListener("click", () => {
  if (!designSrc) return;
  const sel = document.getElementById("zd-kind"), keep = sel.value;
  sel.innerHTML = "";
  for (const z of Object.keys(zoneKits())) sel.appendChild(Object.assign(document.createElement("option"), { value: z, textContent: z }));
  if ([...sel.options].some(o => o.value === keep)) sel.value = keep;
  zdKit(); zdHow();
  document.getElementById("zd-mode").textContent = live.on
    ? "Live: the room is added to the ship on screen now."
    : "All at once: the room joins the panel's settings and the ship is generated.";
  zd.showModal();
});
zd.addEventListener("close", () => {
  if (zd.returnValue !== "add") return;
  let kind = document.getElementById("zd-kind").value;
  const moulded = document.getElementById("zd-how").value === "moulded";
  if (kind === "spare" && !moulded) kind = "";              // a bolted-on spare room: no zone asked
  const step = { targets: {} };
  for (const i of document.querySelectorAll("#zd-kit input")) {
    const n = parseInt(i.value) || 0;
    if (n <= 0) continue;
    step.targets[i.dataset.target] = "+" + n;
    // the panel's row: that many more than it asks for now
    const tr = document.querySelector(`#targets tbody tr[data-target="${i.dataset.target}"]`);
    const s = tr.querySelector("select"), inp = tr.querySelector("input");
    const now = wantedOf(parseFloat(tr.dataset.value), s.value, parseFloat(inp.value));
    s.value = "="; inp.value = now + n;
    inp.dispatchEvent(new Event("input"));
  }
  if (moulded && kind === "airlock") {              // cut through the hull wall, the hull lengthened first
    const n = Math.max(0, parseInt(document.getElementById("zd-cells").value) || 0);
    if (n > 0) {
      step.stretch = { at: "auto", by: n, moulded: true, fit: 0 };
      const by = document.getElementById("stretch-by");
      by.value = (parseInt(by.value) || 0) + n;
      by.dispatchEvent(new Event("input"));
      stretchMoulded.checked = true;
      document.getElementById("stretch-fit").disabled = false;
      loadStretchCuts();
    }
    const g = { floor: 2, side: "auto", symmetry: "none", twin: "spare", zone: kind, how: "hull",
      automation: document.getElementById("zd-auto").value };
    if (document.getElementById("zd-tank").checked) g.tank = true;
    step.grow = [g];
    fixGrow = [...(fixGrow || []), g];
    showGrow();
  } else if (moulded) {
    const cells = Math.max(1, parseInt(document.getElementById("zd-cells").value) || 4);
    const rooms = document.getElementById("zd-rooms").value;
    step.stretch = Object.assign({ at: "auto", by: cells, moulded: true, zone: [kind], fit: 0 }, rooms ? { rooms: "enclosed" } : {},
      rooms === "across" ? { walls: "across" } : {});
    const by = document.getElementById("stretch-by");                    // the panel: that much longer, zoned
    by.value = (parseInt(by.value) || 0) + cells;
    by.dispatchEvent(new Event("input"));
    stretchMoulded.checked = true;
    document.getElementById("stretch-fit").disabled = false;
    setStretchZone(kind);
    if (rooms) document.getElementById("stretch-rooms").value = rooms;
    loadStretchCuts();
  } else {
    step.grow = [{ floor: Math.max(1, parseInt(document.getElementById("zd-floor").value) || 6),
      side: document.getElementById("zd-side").value, symmetry: document.getElementById("zd-sym").value,
      twin: document.getElementById("zd-twin").value, zone: kind }];
    if (kind === "airlock") {        // the room's shape follows: its tank 3 deep, the interlock's controllers 3 wide
      const g = step.grow[0], locked = document.getElementById("zd-auto").value === "interlock";
      g.automation = document.getElementById("zd-auto").value;
      if (document.getElementById("zd-tank").checked) g.tank = true;
      g.floor = Math.max(g.floor, g.tank && locked ? 10 : g.tank || locked ? 6 : 0);
    }
    fixGrow = [...(fixGrow || []), step.grow[0]];
    showGrow();
  }
  saveSession();
  if (live.on) liveStep(step);
  else build(buildRequest());
});

// ---- the shared instance (shared.py; python -m generator serve --shared-instance): every page on the server shows
// the same thing, and the command line sees it and can change it. The state is sections (design, view, build, live,
// result, and busy: a build is running), each replaced whole by whoever changes it. This page posts a section when something in it changes here
// (a moment later, and only when it differs from what was last sent or applied), and applies what others post.
// While it applies, and for a moment after, it posts nothing: what it applied is the new baseline, unless the user did
// something here meanwhile (then every section is told as it stands). A page opened on a link to a source (?src=)
// stays a page of its own.
var share = { on: false, me: Math.random().toString(36).slice(2, 10), rev: -1, hold: 0, last: {}, timers: {}, extra: {},
  setting: false, touched: 0, touchedAt: {}, log: [], busy: null, queue: Promise.resolve(), seen: {} };   // seen: each section's revision known here    // setting: this page is putting controls as another has them (not the user)
function shareLog(...a) {                      // the last few hundred sharing events, for diagnosis (window.__share.log)
  share.log.push([Math.round(performance.now()), ...a]);
  if (share.log.length > 300) share.log.shift();
}
const SHARED = ["design", "view", "build", "live"];   // the sections a page tells (result: once a build; busy: the server)

function shareBusy() {                         // a build is running somewhere on the shared instance
  return !!(share && share.on && share.busy && share.busy.on && Date.now() - Math.max(share.busy.since || 0, share.busy.heard || 0) < 15 * 60 * 1000);
}
function shareSetBusy(b) {
  share.busy = b;
  busyUI();
  if (building) return;                        // this page's own: it says so already
  const st = document.getElementById("build-status");
  if (shareBusy()) st.textContent = "Generating ... (started from " + (b.from || "elsewhere") + ")";
  else if (st.textContent.startsWith("Generating ...")) st.textContent = "";
}
function shareSetLive(v) {
  Object.assign(live, { on: !!v.on, cur: v.cur || null, anchor: v.anchor || null, steps: v.steps || 0,
    history: v.history || [], panel: v.panel || null });
  document.getElementById("gen-mode").value = live.on ? "live" : "all";
  liveUI();
  viewUI();                                    // the working copy's name in the view list: live, or not
}

function shareGet(name) {
  if (name === "design") {
    if (!designSrc || !designInfo) return undefined;       // between sources: nothing to tell yet
    return { src: designSrc, panelSrc, request: buildRequest(), chain: chain ? chain.id : null, gens: chain ? chain.gens.length : 0,
      bp: buildSrc, working, shown: shownGen, base: baseGen, shownSrc: currentSrc, stamp: shownStamp, key: viewKey };
  }
  if (name === "view") {
    const r3 = v => v.toArray().map(x => Math.round(x * 1000) / 1000);
    return { cut: Object.fromEntries(AXES.map(a => [a, { on: !!cut[a].on, pos: cut[a].pos, flip: !!cut[a].flip }])),
      fade: fadeOpacity, follow: followCamera, planes: showPlanes,
      rooms: document.getElementById("show-rooms").checked, frame: document.getElementById("show-frame").checked,
      zoneCut: document.getElementById("zone-cut").checked,
      zones: zoneSel.map(d => ({ label: d.label, keys: [...(d.keys || [])] })),
      surround, cam: { p: r3(camera.position), t: r3(controls.target) } };
  }
  if (name === "live") return { on: live.on, cur: live.cur, anchor: live.anchor, steps: live.steps, history: live.history, panel: live.panel };
  if (name === "build") {
    return { on: bm.on, base: bm.on ? bm.base : null, src: bm.on ? bm.src : null, edits: bm.on ? bm.edits : [],
      sel: bm.on && bm.sel ? { g: bm.sel.g, at: bm.sel.b.min } : null };
  }
  return share.extra[name];
}

function sharePublish(name, data) {           // a section may have changed here: posted shortly, if it has
  if (!share || !share.on) return;
  if (share.hold) { if (name !== "view") shareLog("held", name); return; }
  if (data !== undefined) share.extra[name] = data;
  clearTimeout(share.timers[name]);
  share.timers[name] = setTimeout(() => {
    const quiet = why => { if (name !== "view") shareLog("not told", name, why); };
    if (share.hold) return quiet("applying");
    let d;
    try { d = shareGet(name); } catch (e) { return quiet(String(e)); }      // mid-load: the next change tells it
    if (d === undefined) return quiet("not loaded");
    const body = JSON.stringify(d);
    if (share.last[name] === body) return quiet("unchanged");
    share.last[name] = body;
    // based on the section as last seen here: refused when another changed it since (that change is on its way)
    const bases = name in share.seen && name !== "result" ? `,"bases":{${JSON.stringify(name)}:${share.seen[name]}}` : "";
    fetch("/api/shared", { method: "POST", headers: { "Content-Type": "application/json" },
      body: `{"client":${JSON.stringify(share.me)}${bases},"sections":{${JSON.stringify(name)}:${body}}}` })
      .then(x => x.json()).then(x => {
        if (name !== "view") shareLog("posted", name, x.rev, (x.refused || []).join());
        if ((x.refused || []).includes(name)) share.last[name] = null;
        else if (x.rev) share.seen[name] = Math.max(share.seen[name] ?? -1, x.rev);
      }).catch(e => shareLog("post failed", name, String(e)));
  }, name === "view" ? 120 : 200);
}

// The user changed this section here a moment ago and it isn't told yet (it waits a moment, or was refused): theirs
// stands, and is told now, over what arrives (the last to act wins, not the last message to arrive).
function shareMine(name) {
  if (!SHARED.includes(name) || performance.now() - (share.touchedAt[name] || -1e9) > 3000) return false;
  let d;
  try { d = shareGet(name); } catch (e) { return false; }
  return d !== undefined && share.last[name] !== undefined && JSON.stringify(d) !== share.last[name];
}
function shareForce(name) {
  clearTimeout(share.timers[name]);
  const body = JSON.stringify(shareGet(name));
  share.last[name] = body;
  fetch("/api/shared", { method: "POST", headers: { "Content-Type": "application/json" },
    body: `{"client":${JSON.stringify(share.me)},"sections":{${JSON.stringify(name)}:${body}}}` })
    .then(x => x.json()).then(x => { if (x.rev) share.seen[name] = Math.max(share.seen[name] ?? -1, x.rev); }).catch(() => {});
}

async function shareSetDesign(d) {
  let fresh = false;
  if (d.src !== designSrc) {
    sessionRestore = null;
    const sel = document.getElementById("source");
    if (![...sel.options].some(o => o.value === d.src)) await sources(d.src);
    sel.value = d.src;
    await load(d.src);
    fresh = true;
  }
  await designReady;
  if (!designInfo || designSrc !== d.src) return;
  if (d.chain) {
    if (!chain || chain.id !== d.chain || chain.gens.length !== d.gens) {
      try {
        const c = await (await fetch("/api/chain?id=" + encodeURIComponent(d.chain))).json();
        if (!c.error) chain = c;
      } catch (e) { /* the list stays as it was */ }
    }
  } else chain = null;
  buildSrc = d.bp || null; working = d.working || null; baseGen = d.base || 0; shownGen = d.shown || 0;
  if (buildSrc) buildCount += 1;
  document.getElementById("view-switch").hidden = !(buildSrc || (chain && chain.gens.length));
  live.muted = true;                                       // the panel put as the other page has it isn't a live step
  clearTimeout(live.timer);
  try {
    if (d.panelSrc) await rebase(d.panelSrc);
    share.setting = true;
    if (d.request) applySettings(d.request);
  } catch (e) { console.error("se-generator: shared settings:", e); }
  finally {
    share.setting = false;
    setTimeout(() => { clearTimeout(live.timer); live.muted = false; }, 700);
  }
  viewUI();
  const shown = d.shownSrc || d.src;
  if (shown !== currentSrc || (d.stamp !== shownStamp && !(fresh && shown === d.src))) {
    await load(shown, { asBuild: true, keepCamera: true, analysisKey: d.key || shown,
      label: d.shown > 0 ? "generation " + d.shown : d.shown < 0 ? "the generated ship" : "the source" });
  }
  shownStamp = d.stamp;
}

function shareSetView(v) {
  const el = id => document.getElementById(id);
  for (const a of AXES) {
    const c = (v.cut || {})[a];
    if (!c) continue;
    cut[a].on = !!c.on; cut[a].pos = c.pos; cut[a].flip = !!c.flip; cut[a].placed = true;
    el("cut-" + a).checked = cut[a].on;
    el("pos-" + a).value = c.pos; el("val-" + a).value = (+c.pos).toFixed(2);
    el("flip-" + a).setAttribute("aria-pressed", cut[a].flip);
    el("flip-" + a).disabled = !!v.follow;
  }
  fadeOpacity = v.fade; el("cut-fade").value = v.fade; el("val-fade").value = (+v.fade).toFixed(2);
  followCamera = !!v.follow; el("cut-auto").checked = followCamera;
  showPlanes = !!v.planes; el("cut-show").checked = showPlanes;
  applyCutaway();
  for (const [id, on] of [["show-rooms", v.rooms], ["show-frame", v.frame]]) {
    if (el(id).checked !== !!on) { el(id).checked = !!on; el(id).dispatchEvent(new Event("change")); }
  }
  el("zone-cut").checked = !!v.zoneCut;
  zoneSel = (v.zones || []).map(d => ({ label: d.label, keys: new Set(d.keys) }));
  applyZones();
  // (model detail and texture size are each device's own: a tablet draws low detail, this needn't)
  for (const [id, val, now] of [["surround", v.surround, surround]]) {
    if (val !== undefined && String(val) !== String(now)) { el(id).value = String(val); el(id).dispatchEvent(new Event("change")); }
  }
  if (v.cam) {
    camera.position.fromArray(v.cam.p);
    controls.target.fromArray(v.cam.t);
    controls.update();
  }
}

async function shareSetBuild(b) {
  if (b.on && !bm.on) await enterBuild(b);
  else if (!b.on && bm.on) exitBuild();
  else if (b.on && (b.src !== bm.src || JSON.stringify(b.edits) !== JSON.stringify(bm.edits))) {
    bm.base = b.base; bm.src = b.src; bm.edits = b.edits || [];
    await bmLoadBlocks();
    const n = bm.edits.length;
    document.getElementById("build-status").textContent = n ? `${n} edit${n > 1 ? "s" : ""}` : "no edits";
    document.getElementById("build-validate").hidden = !n;
    bmUndoState();
  }
  if (!b.on) return;
  const blk = b.sel ? bm.cellOf[b.sel.g]?.get(b.sel.at.join(",")) : null;
  const now = bm.sel ? bm.sel.g + ":" + bm.sel.b.min.join(",") : "";
  if ((blk ? b.sel.g + ":" + blk.min.join(",") : "") !== now) bmSelect(blk ? { g: b.sel.g, b: blk } : null);
}

function shareSetResult(x) {
  if (!x || !x.r || !designInfo) return;
  const req = x.req || {};                     // only the build of what's loaded here: not an earlier source's
  if (x.r.status === "built" ? ![x.r.scene_src, "file:" + x.r.bp].includes(buildSrc)
    : ![designSrc, currentSrc, panelSrc].includes(req.src)) return;
  const built = reportBuild(x.req || {}, x.r);
  if (built) document.getElementById("build-status").textContent =
    `generated in ${x.r.seconds ?? "?"} s` + (x.from ? ` (from ${x.from})` : " (from another page)");
  if (built && x.from && live.on) {            // the command line's build: the ship live steps apply to now
    live.cur = live.anchor = buildSrc; live.steps = 0; live.history = []; live.panel = buildRequest(); liveUI();
  }
  recents();
}

async function shareApply(sections) {          // others' sections, in the order they depend on each other
  share.hold += 1;
  const began = performance.now();
  try {
    for (const name of [...SHARED, "result"]) {
      const sec = sections[name];
      if (!sec || sec.by === share.me) continue;
      if (shareMine(name)) { shareLog("kept mine", name); delete sections[name]; shareForce(name); continue; }
      shareLog("apply", name, sec.rev, sec.by);
      try {
        if (name === "design") await shareSetDesign(sec.data);
        else if (name === "view") { share.setting = true; try { shareSetView(sec.data); } finally { share.setting = false; } }
        else if (name === "build") await shareSetBuild(sec.data);
        else if (name === "live") shareSetLive(sec.data);
        else shareSetResult(sec.data);
      } catch (e) { console.error("se-generator: shared " + name + ":", e); }
    }
  } finally {
    setTimeout(() => {                         // an applied section as it is here now is the baseline, not news;
      share.hold -= 1;                         // what applying it changed in another (a load framed the camera) is told
      for (const name of SHARED) {
        const mine = (share.touchedAt[name] || 0) > began;   // the user acted here while it applied: that's news too
        if (mine) { shareLog("mine after apply", name); share.last[name] = null; }   // told whatever was last sent
        if (mine || !sections[name] || sections[name].by === share.me) { sharePublish(name); continue; }
        try { const d = shareGet(name); if (d !== undefined) share.last[name] = JSON.stringify(d); } catch (e) { /* later */ }
      }
    }, 900);
  }
}

async function shareFollow() {
  for (;;) {
    try {
      const r = await (await fetch(`/api/shared?rev=${share.rev}&wait=1`)).json();
      if (!r.shared) return;
      if (r.rev < share.rev) share.rev = -1;               // the server started over: everything is news
      for (const [k, v] of Object.entries(r.sections || {})) share.seen[k] = Math.max(share.seen[k] ?? -1, v.rev);
      const news = Object.fromEntries(Object.entries(r.sections || {}).filter(([, v]) => v.by !== share.me));
      share.rev = r.rev;
      if (news.busy) { shareSetBusy(news.busy.data); delete news.busy; }
      // applied in turn, without holding up the next request: a slow one (a ship loading) mustn't delay busy
      if (Object.keys(news).length) share.queue = share.queue.then(() => shareApply(news));
    } catch (e) { await new Promise(done => setTimeout(done, 2000)); }   // the server is away: tried again
  }
}

async function shareStart() {                  // true when a shared instance has something loaded (this page shows it)
  let r;
  try { r = await (await fetch("/api/shared?rev=-1")).json(); } catch (e) { return false; }
  if (!r.shared) return false;
  share.on = true;
  share.rev = r.rev;
  document.getElementById("shared-badge").hidden = false;
  for (const id of ["cutaway", "analysis-box", "surround"]) {
    for (const ev of ["input", "change", "click"]) document.getElementById(id).addEventListener(ev, () => sharePublish("view"));
  }
  controls.addEventListener("change", () => sharePublish("view"));
  const AREAS = [["design", "#build-controls, #gen-bar, #view-switch, #source, #recents, #gen-msg, dialog"],
    ["view", "#cutaway, #analysis-box, #detail, #tex-size, #surround, canvas"],
    ["build", "#build-ui, #block-pop, #build-settings, #build-menu, #build-report, canvas"]];
  for (const ev of ["pointerdown", "keydown", "wheel", "input", "change", "click"]) {
    window.addEventListener(ev, e => {         // what the user did here, by the section it's in (anywhere else: all)
      if (share.setting) return;
      const t = performance.now(), el = e.target && e.target.closest ? e.target : null;
      const hit = AREAS.filter(([, sel]) => el && el.closest(sel)).map(([n]) => n);
      for (const n of hit.length ? hit : SHARED) share.touchedAt[n] = t;
      if (hit.includes("design")) share.touchedAt.live = t;
      share.touched = t;
    }, true);
  }
  for (const [k, v] of Object.entries(r.sections)) share.seen[k] = v.rev;
  if (r.sections.busy) { shareSetBusy(r.sections.busy.data); delete r.sections.busy; }
  const has = !!(r.sections.design && r.sections.design.data && r.sections.design.data.src);
  if (has) {
    for (const sec of Object.values(r.sections)) sec.by = "";          // a page that just opened takes it all
    share.queue = share.queue.then(() => shareApply(r.sections));
  }
  shareFollow();                               // at once: what changes while this page loads isn't missed or late
  return has;
}
window.__share = share; window.__shareGet = shareGet; window.__request = buildRequest; window.__applySettings = applySettings;   // for scripted tests

// ---- drawn on demand: the view is redrawn while something may be changing it, and left as it is otherwise (a
// still view costs the graphics card nothing). What wakes it: the camera moving, anything the user does, any request
// to the server coming back (a ship, an analysis, a build, a shared change), a texture arriving. Each keeps it drawing
// for a moment after, which covers what follows from it; and each is drawn at least once, however slowly this
// device draws (a frame can take longer than the moment).
// A browser that stops giving animation frames to a still page (a headless one does) is drawn from a timer instead.
var renderUntil = 0, renderOnce = true, renderTimer = null;
function wakeRender(ms = 1500) {
  renderOnce = true;
  renderUntil = Math.max(renderUntil, performance.now() + ms);
  if (!renderTimer) renderTimer = setTimeout(() => { renderTimer = null; if (renderOnce) drawView(); }, 150);
}
function drawView() {
  renderOnce = false;
  if (followCamera && solidPlanes.length) orientPlanes();      // the faded side keeps facing the viewer
  renderer.render(scene, camera);
}
{
  const fetch0 = window.fetch.bind(window);
  window.fetch = (...a) => fetch0(...a).finally(() => wakeRender());
  controls.addEventListener("change", () => wakeRender(300));
  for (const ev of ["pointerdown", "pointerup", "wheel", "keydown", "keyup", "input", "change", "click"]) {
    window.addEventListener(ev, () => wakeRender(), true);
  }
  canvas.addEventListener("pointermove", () => wakeRender(300));
  window.addEventListener("resize", () => wakeRender());
  document.addEventListener("visibilitychange", () => wakeRender());
  wakeRender(3000);
}
// ---- flying the camera as the game's spectator or a character's jetpack (the owner, 2026-11-20: "use asdwc and the
// space bar to move the camera around the same way I would as a character or spectator camera in the game"): W and S
// along the view, A and D sideways, Space up and C down, Shift faster. The orbit's centre moves with the camera, so
// the mouse still orbits the point ahead. Not while typing, nor in build mode with a block selected (those keys
// move the block there).
const FLY = { KeyW: [0, 0, -1], KeyS: [0, 0, 1], KeyA: [-1, 0, 0], KeyD: [1, 0, 0], Space: [0, 1, 0], KeyC: [0, -1, 0] };
const FLY_SPEED = 10, FLY_FAST = 5;                            // metres a second; Shift's multiple
const flyKeys = new Set();
let flyShift = false, flyLast = 0;
function flyOwns(e) {
  if (e.ctrlKey || e.metaKey || e.altKey) return false;
  const t = e.target;
  if (t && t.closest && t.closest("input, select, textarea, [contenteditable]")) return false;
  return !(typeof bm !== "undefined" && bm.on && (bm.sel || (typeof bp !== "undefined" && bp.key)));
}
window.addEventListener("keydown", e => {
  if (e.key === "Shift") flyShift = true;
  if (!FLY[e.code] || !flyOwns(e)) return;
  e.preventDefault();                                          // (Space never scrolls the page or presses a button)
  if (!flyKeys.size) flyLast = performance.now();
  flyKeys.add(e.code);
  wakeRender(300);
});
window.addEventListener("keyup", e => {
  if (e.key === "Shift") flyShift = false;
  if (FLY[e.code] && flyKeys.delete(e.code) && e.code === "Space") e.preventDefault();
});
window.addEventListener("blur", () => { flyKeys.clear(); flyShift = false; });
function flyStep() {
  if (!flyKeys.size) return;
  const now = performance.now(), dt = Math.min(0.1, (now - flyLast) / 1000);
  flyLast = now;
  const fwd = new THREE.Vector3(), right = new THREE.Vector3();
  camera.getWorldDirection(fwd);
  right.crossVectors(fwd, camera.up).normalize();
  const up = camera.up.clone().normalize();
  const v = new THREE.Vector3();
  for (const k of flyKeys) {
    const [x, y, z] = FLY[k];
    v.addScaledVector(right, x).addScaledVector(up, y).addScaledVector(fwd, -z);
  }
  if (v.lengthSq() === 0) return;
  v.normalize().multiplyScalar(FLY_SPEED * (flyShift ? FLY_FAST : 1) * dt);
  camera.position.add(v);
  controls.target.add(v);
  wakeRender(300);
}
renderer.setAnimationLoop(() => {
  flyStep();
  controls.update();                                           // (damping: the camera glides on after a drag)
  if (renderOnce || performance.now() <= renderUntil) drawView();
});
sources();
knobs();
const query = new URLSearchParams(location.search);
if (query.get("rooms") === "0") document.getElementById("show-rooms").checked = false;   // a link without the overlay
if (query.get("frame") === "0") document.getElementById("show-frame").checked = false;
const pre = query.get("src");
recents();
if (pre) load(pre);                                  // (it analyses as it loads; a link to a source is a page of its own)
else if (await shareStart()) { /* a shared instance with something loaded: this page shows it */ }
else {                                               // no source in the link: the last session's, if any
  let ses = null;
  try { ses = JSON.parse(localStorage.getItem(SESSION_KEY) || "null"); } catch (e) { ses = null; }
  if (ses && ses.src) {
    sessionRestore = { src: ses.src, request: ses.request || {}, bp: ses.bp, chain: ses.chain,
      note: "settings restored from your last session (Reset settings clears them)" };
    (async () => { await sources(ses.src); document.getElementById("source").value = ses.src; load(ses.src); })();
  }
}
