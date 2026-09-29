// The generator's viewer: loads a scene from the API and draws each block type as one instanced mesh.
import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";

const canvas = document.getElementById("view");
const status = document.getElementById("status");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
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
  design.traverse(o => { if (o.isInstancedMesh) o.dispose(); });
  design = new THREE.Group();
  scene.add(design);
}

async function load(src) {
  status.textContent = "Loading " + src + " ...";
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
      side: THREE.DoubleSide, transparent: v.glass, opacity: v.glass ? 0.45 : 1 });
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
    n += v.m.length;
  }
  document.getElementById("info").innerHTML =
    `<b>${s.name || "(unnamed)"}</b>${s.author ? " by " + s.author : ""}<br>${s.blocks} blocks, ${s.grids} grid${s.grids > 1 ? "s" : ""}, ${Object.keys(s.keys).length} block types`;
  status.textContent = `${n} blocks drawn. Drag to orbit, right-drag to pan, wheel to zoom.`;
  frame();
}

async function sources() {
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
  sel.addEventListener("change", () => { if (sel.value) load(sel.value); });
  const pre = new URLSearchParams(location.search).get("src");
  if (pre) sel.value = pre;
}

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
        if (k.source === "classes") choices = Object.keys(sc.classes);
        if (k.source === "sub_classes") choices = Object.values(sc.classes).flatMap(c => Object.keys(c.sub_classes));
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
document.getElementById("grid").addEventListener("click", () => {
  if (gridHelper) { scene.remove(gridHelper); gridHelper = null; return; }
  gridHelper = new THREE.GridHelper(400, 160, 0x445060, 0x2a3038);
  scene.add(gridHelper);
});

resize();
renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
sources();
knobs();
const pre = new URLSearchParams(location.search).get("src");
if (pre) load(pre);
