// The generator's viewer: loads a scene from the API and draws each block type as one instanced mesh.
import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";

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

// Plane positions snap to the small-grid cell faces of the first grid: blocks are centred on whole cells, so
// faces lie at 0.25 + 0.5k m (a large-grid face, 1.25 + 2.5k, is every fifth one). A cut on a face then
// separates whole cells instead of slicing them.
const SNAP = 0.5, SNAP_AT = 0.25;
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
      cut[a].pos = parseFloat(pos.value);
      val.value = cut[a].pos.toFixed(2);
      orientPlanes();
      placeOutline(a);
    });
    // the typed value: any position (the slider shows it within the design's span)
    val.addEventListener("input", () => {
      const v = parseFloat(val.value);
      if (isNaN(v)) return;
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

function rangeCutaway() {
  // the sliders span the loaded design, each plane starting at its middle
  bounds = new THREE.Box3().setFromObject(design);
  if (bounds.isEmpty()) return;
  for (const a of AXES) {
    const pos = document.getElementById("pos-" + a);
    pos.min = snapDown(bounds.min[a]);             // on the lattice, so the slider's steps are cell faces
    pos.max = snapUp(bounds.max[a]);
    cut[a].pos = snap((bounds.min[a] + bounds.max[a]) / 2);
    pos.value = cut[a].pos;
    document.getElementById("val-" + a).value = cut[a].pos.toFixed(2);
  }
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

function frame() {
  const box = new THREE.Box3().setFromObject(design);
  if (box.isEmpty()) return;
  const c = box.getCenter(new THREE.Vector3());
  const r = box.getSize(new THREE.Vector3()).length() / 2;
  controls.target.copy(c);
  camera.position.copy(c).add(new THREE.Vector3(r * 1.2, r * 0.8, r * 1.6));
  camera.near = Math.max(r / 500, 0.05);
  camera.far = r * 50;
  camera.updateProjectionMatrix();
}

async function fetchMeshes(keys) {
  const want = keys.filter(k => !meshCache.has(k));
  for (let i = 0; i < want.length; i += 60) {          // in batches, to keep URLs short
    const part = want.slice(i, i + 60);
    const res = await fetch("/api/meshes?keys=" + encodeURIComponent(part.join(",")));
    const index = JSON.parse(res.headers.get("X-Mesh-Index") || "{}");
    const data = new Float32Array(await res.arrayBuffer());
    for (const [k, [at, n]] of Object.entries(index)) {
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.BufferAttribute(data.slice(at * 3, (at + n) * 3), 3));
      g.computeVertexNormals();
      meshCache.set(k, g);
    }
  }
}

function clearDesign() {
  scene.remove(design);
  design.traverse(o => { if (o.isInstancedMesh) { o.material.dispose(); o.dispose(); } });
  design = new THREE.Group();
  scene.add(design);
  solidMats.length = 0;
  fadedMats.length = 0;
  fadedMeshes.length = 0;
}

// ---- analysis overlay (phase 1): rooms by label, drawn through the hull, and the design's frame
const ROOM_COLOURS = { hall: 0x6fa6e6, bridge: 0xd2a23a, quarters: 0x9c7ae0, airlock: 0xe06a5a, bathroom: 0x5ac8c8,
  medbay: 0xe07aa8, galley: 0xe0a05a, engineering: 0x8fbf5a, production: 0x5a9c6f, "cargo hold": 0xb08a5a,
  hangar: 0x7a8ca0, farm: 0x6fcf6f, lab: 0x5aa0e0, office: 0xc0b070, armory: 0xa05a5a, passage: 0x9098a0 };
let overlay = new THREE.Group();
scene.add(overlay);
let roomsGroup = null, frameGroup = null, currentSrc = null;

function clearOverlay() {
  overlay.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
  scene.remove(overlay);
  overlay = new THREE.Group();
  scene.add(overlay);
  roomsGroup = frameGroup = null;
  document.getElementById("room-legend").innerHTML = "";
}

function drawOverlay(ov) {
  clearOverlay();
  roomsGroup = new THREE.Group();
  const box = new THREE.BoxGeometry(ov.cell * 0.92, ov.cell * 0.92, ov.cell * 0.92);
  const byLabel = {};
  for (const r of ov.rooms) (byLabel[r.label] = byLabel[r.label] || []).push(...r.cells);
  const legend = document.getElementById("room-legend");
  for (const [label, cells] of Object.entries(byLabel)) {
    const colour = ROOM_COLOURS[label] ?? 0xbbbbbb;
    const mat = new THREE.MeshBasicMaterial({ color: colour, transparent: true, opacity: 0.32, depthTest: false, depthWrite: false });
    const im = new THREE.InstancedMesh(box, mat, cells.length);
    const m4 = new THREE.Matrix4();
    cells.forEach((c, i) => im.setMatrixAt(i, m4.makeTranslation(c[0], c[1], c[2])));
    im.renderOrder = 3;
    roomsGroup.add(im);
    const sp = document.createElement("span");
    sp.style.setProperty("--c", "#" + colour.toString(16).padStart(6, "0"));
    sp.textContent = `${label} (${cells.length})`;
    legend.appendChild(sp);
  }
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
  }
}

async function analyse() {
  if (!currentSrc) return;
  const btn = document.getElementById("analyse"), st = document.getElementById("analysis-status");
  const out = document.getElementById("analysis");
  btn.disabled = true;
  st.textContent = "Analysing ...";
  const t = performance.now();
  try {
    const res = await fetch("/api/analysis?src=" + encodeURIComponent(currentSrc));
    const a = await res.json();
    if (a.error) { st.textContent = a.error; return; }
    out.textContent = a.text;
    out.hidden = false;
    if (a.overlay) drawOverlay(a.overlay);
    st.textContent = `done in ${((performance.now() - t) / 1000).toFixed(1)} s`;
  } catch (e) {
    st.textContent = "failed: " + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function load(src) {
  status.textContent = "Loading " + src + " ...";
  currentSrc = src;
  clearOverlay();
  document.getElementById("analysis").hidden = true;
  document.getElementById("analysis-status").textContent = "";
  document.getElementById("analyse").disabled = false;
  const res = await fetch("/api/scene?src=" + encodeURIComponent(src));
  const s = await res.json();
  if (s.error) { status.textContent = s.error; return; }
  await fetchMeshes(Object.entries(s.keys).filter(([, v]) => v.mesh).map(([k]) => k));
  clearDesign();
  const m4 = new THREE.Matrix4(), col = new THREE.Color();
  let n = 0;
  for (const [key, v] of Object.entries(s.keys)) {
    let geo = meshCache.get(key);
    if (!geo) {
      const cell = v.cell;
      geo = new THREE.BoxGeometry(v.size[0] * cell * 0.98, v.size[1] * cell * 0.98, v.size[2] * cell * 0.98);
    }
    const mat = new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.15, flatShading: true,
      side: THREE.DoubleSide, transparent: v.glass, opacity: v.glass ? 0.45 : 1, clippingPlanes: solidPlanes });
    mat.onBeforeCompile = dropBackFacesOnCut;
    solidMats.push(mat);
    const im = new THREE.InstancedMesh(geo, mat, v.m.length);
    v.m.forEach((m, i) => {
      m4.set(m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[8], m[9], m[10], m[11], 0, 0, 0, 1);
      im.setMatrixAt(i, m4);
      im.setColorAt(i, col.setRGB(v.c[i][0], v.c[i][1], v.c[i][2], THREE.SRGBColorSpace));
    });
    im.instanceMatrix.needsUpdate = true;
    if (im.instanceColor) im.instanceColor.needsUpdate = true;
    im.userData.key = key;
    design.add(im);
    // the faded twin: the same instances, only the cut side, see-through and never hiding what's behind it
    const fmat = new THREE.MeshStandardMaterial({ roughness: 0.55, metalness: 0.15, flatShading: true,
      side: THREE.DoubleSide, transparent: true, opacity: fadeOpacity, depthWrite: true,
      clippingPlanes: fadedPlanes, clipIntersection: true });
    fadedMats.push(fmat);
    const fim = new THREE.InstancedMesh(geo, fmat, v.m.length);
    fim.instanceMatrix = im.instanceMatrix;
    fim.instanceColor = im.instanceColor;
    fim.renderOrder = 1;
    fim.visible = false;
    fim.userData.faded = true;
    design.add(fim);
    fadedMeshes.push(fim);
    n += v.m.length;
  }
  document.getElementById("info").innerHTML =
    `<b>${s.name || "(unnamed)"}</b>${s.author ? " by " + s.author : ""}<br>${s.blocks} blocks, ${s.grids} grid${s.grids > 1 ? "s" : ""}, ${Object.keys(s.keys).length} block types`;
  status.textContent = `${n} blocks drawn. Drag to orbit, right-drag to pan, wheel to zoom.`;
  frame();
  rangeCutaway();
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
  if (keep) { sel.value = keep; return; }
  sel.addEventListener("change", () => { if (sel.value) load(sel.value); });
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
      if (k.learned) {                     // the corpus's range for this knob (calibrate.py), per class
        const lines = Object.entries(k.learned.by_class).map(([c, [lo, med, hi]]) =>
          `${c}: ${med} (${lo}–${hi})`);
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
        for (const c of choices) { const o = document.createElement("option"); o.textContent = c; input.appendChild(o); }
        input.value = k.default;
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

document.getElementById("fit").addEventListener("click", frame);
document.getElementById("analyse").addEventListener("click", analyse);
document.getElementById("show-rooms").addEventListener("change", e => { if (roomsGroup) roomsGroup.visible = e.target.checked; });
document.getElementById("show-frame").addEventListener("change", e => { if (frameGroup) frameGroup.visible = e.target.checked; });
document.getElementById("grid").addEventListener("click", () => {
  if (gridHelper) { scene.remove(gridHelper); gridHelper = null; return; }
  gridHelper = new THREE.GridHelper(400, 160, 0x445060, 0x2a3038);
  scene.add(gridHelper);
});

resize();
setupCutawayControls();
renderer.setAnimationLoop(() => {
  controls.update();
  if (followCamera && solidPlanes.length) orientPlanes();      // the faded side keeps facing the viewer
  renderer.render(scene, camera);
});
sources();
knobs();
const pre = new URLSearchParams(location.search).get("src");
if (pre) load(pre).then(() => { if (new URLSearchParams(location.search).has("analyse")) analyse(); });
