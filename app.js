// FES Aragón 3D walkthrough. World data is in metres: x = east, y = north.
// three.js coordinates: x = east, y = up, z = -north.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MapControls } from 'three/addons/controls/MapControls.js';

{
const $ = (s) => document.querySelector(s);
const EYE = 1.65;
const coarse = matchMedia('(pointer: coarse)').matches;

// ------------------------------------------------------------------ renderer, scene, sky
const canvas = $('#c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(devicePixelRatio, coarse ? 1.5 : 1.75));
renderer.setSize(innerWidth, innerHeight);
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
const maxAniso = Math.min(8, renderer.capabilities.getMaxAnisotropy());

const scene = new THREE.Scene();
const HAZE = new THREE.Color(0xc3d1dd);
scene.fog = new THREE.Fog(HAZE, 220, 1600);
const camera = new THREE.PerspectiveCamera(68, innerWidth / innerHeight, 0.1, 6000);

const SUN_DIR = new THREE.Vector3().setFromSphericalCoords(1, THREE.MathUtils.degToRad(42), THREE.MathUtils.degToRad(-28));

function makeSky() {
  const m = new THREE.Mesh(new THREE.SphereGeometry(3000, 32, 16), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { top: { value: new THREE.Color(0x4a86cf) }, horizon: { value: HAZE.clone() }, sunDir: { value: SUN_DIR } },
    vertexShader: `varying vec3 vDir;
      void main(){ vDir = normalize(position); vec4 p = projectionMatrix * modelViewMatrix * vec4(position, 1.0); gl_Position = p.xyww; }`,
    fragmentShader: `uniform vec3 top; uniform vec3 horizon; uniform vec3 sunDir; varying vec3 vDir;
      void main(){
        vec3 d = normalize(vDir);
        float h = max(d.y, 0.0);
        vec3 c = mix(horizon, top, pow(h, 0.5));
        float s = max(dot(d, sunDir), 0.0);
        c += vec3(1.0, 0.92, 0.75) * (pow(s, 900.0) * 6.0 + pow(s, 10.0) * 0.18);
        gl_FragColor = vec4(c, 1.0);
        #include <colorspace_fragment>
      }`,
  }));
  m.frustumCulled = false;
  return m;
}
const sky = makeSky();
scene.add(sky);
{ // soft reflections for the glass from the same sky
  const env = new THREE.Scene();
  env.add(makeSky());
  const lower = new THREE.Mesh(new THREE.SphereGeometry(10, 16, 8, 0, Math.PI * 2, Math.PI / 2, Math.PI / 2),
    new THREE.MeshBasicMaterial({ color: 0x6f6a5c, side: THREE.BackSide }));
  env.add(lower);
  const pm = new THREE.PMREMGenerator(renderer);
  scene.environment = pm.fromScene(env, 0.02).texture;
  scene.environmentIntensity = 0.55;
}

const hemi = new THREE.HemisphereLight(0xdde9f5, 0x8a8068, 1.6);
const sun = new THREE.DirectionalLight(0xfff0d8, 2.9);
sun.castShadow = true;
sun.shadow.mapSize.set(coarse ? 1024 : 2048, coarse ? 1024 : 2048);
sun.shadow.bias = -0.0005;
sun.shadow.normalBias = 0.5;
const sc = sun.shadow.camera;
sc.near = 1; sc.far = 900;
function shadowBox(half) { sc.left = -half; sc.right = half; sc.top = half; sc.bottom = -half; sc.updateProjectionMatrix(); }
shadowBox(95);
scene.add(hemi, sun, sun.target);

// ------------------------------------------------------------------ loading
const manager = new THREE.LoadingManager();
manager.onProgress = (url, done, total) => {
  $('#bar i').style.width = `${Math.round((done / total) * 100)}%`;
  $('#load-msg').textContent = `Cargando ${done} de ${total} archivos`;
};
const texLoader = new THREE.TextureLoader(manager);
const gltfLoader = new GLTFLoader(manager);
const jsonLoader = new THREE.FileLoader(manager).setResponseType('json');

// The models are glTF JSON with the binary embedded as a base64 data: URI (the host does
// not serve .glb). Rebuild a GLB in memory so the loader never has to fetch a data: URL,
// which a strict content security policy may block.
function model(url) {
  return jsonLoader.loadAsync(url).then((gltf) => {
    const uri = gltf.buffers[0].uri;
    delete gltf.buffers[0].uri;
    const b64 = atob(uri.slice(uri.indexOf(',') + 1));
    const bin = new Uint8Array(b64.length);
    for (let i = 0; i < b64.length; i++) bin[i] = b64.charCodeAt(i);
    const js = new TextEncoder().encode(JSON.stringify(gltf));
    const jl = (js.length + 3) & ~3, bl = (bin.length + 3) & ~3;
    const total = 28 + jl + bl, buf = new ArrayBuffer(total), dv = new DataView(buf), u8 = new Uint8Array(buf);
    dv.setUint32(0, 0x46546c67, true); dv.setUint32(4, 2, true); dv.setUint32(8, total, true);
    dv.setUint32(12, jl, true); dv.setUint32(16, 0x4e4f534a, true);
    u8.set(js, 20); u8.fill(0x20, 20 + js.length, 20 + jl);
    dv.setUint32(20 + jl, bl, true); dv.setUint32(24 + jl, 0x004e4942, true);
    u8.set(bin, 28 + jl);
    // Embedded images: hide createImageBitmap while the parser is built so it picks
    // TextureLoader (<img src="blob:">) over ImageBitmapLoader (fetch of a blob: URL).
    const cib = globalThis.createImageBitmap;
    globalThis.createImageBitmap = undefined;
    try { return gltfLoader.parseAsync(buf, ''); } finally { globalThis.createImageBitmap = cib; }
  });
}

function tex(url, { srgb = true, repeat = true } = {}) {
  return texLoader.loadAsync(url).then((t) => {
    t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    t.flipY = false; // all images are stored north-up, rows top to bottom
    if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.anisotropy = maxAniso;
    t.needsUpdate = true;
    return t;
  });
}

const [V, TR, sat, splatA, splatB, detail, tAs, tPa, tGr, tCo, tDi, cityG, assetsG] = await Promise.all([
  jsonLoader.loadAsync('data/viewer.json'),
  jsonLoader.loadAsync('data/trees.json'),
  tex('textures/satellite.jpg', { repeat: false }),
  tex('textures/splat_a.png', { srgb: false, repeat: false }),
  tex('textures/splat_b.png', { srgb: false, repeat: false }),
  tex('textures/ground_detail.png', { srgb: false, repeat: false }),
  tex('textures/ground_asphalt_diff.jpg'),
  tex('textures/ground_paving_diff.jpg'),
  tex('textures/ground_grass_diff.jpg'),
  tex('textures/ground_concrete_diff.jpg'),
  tex('textures/ground_dirt_diff.jpg'),
  model('models/city.json'),
  model('models/assets.json'),
]).catch((err) => {
  $('#load-msg').textContent = 'No se pudo cargar el modelo. Recarga la página.';
  throw err;
});

const [XMIN, YMIN, XMAX, YMAX] = V.bounds;
const GW = XMAX - XMIN, GH = YMAX - YMIN;
const rand = (i) => { const x = Math.sin(i * 12.9898 + 78.233) * 43758.5453; return x - Math.floor(x); };

// ------------------------------------------------------------------ ground
// The ground shader takes its photo coordinates from the world position, so the raised
// walkways from Blender (material ground_raised) share it with the flat ground.
const GB = new THREE.Vector4(XMIN, YMAX, GW, GH);
let groundMat;
{
  const g = new THREE.PlaneGeometry(GW, GH, 1, 1);
  g.rotateX(-Math.PI / 2);
  g.translate((XMIN + XMAX) / 2, 0, -(YMIN + YMAX) / 2);
  const uv = g.attributes.uv;
  for (let i = 0; i < uv.count; i++) uv.setY(i, 1 - uv.getY(i));
  const L = V.groundLum;
  const U = {
    splatA: { value: splatA }, splatB: { value: splatB }, detail: { value: detail }, gb: { value: GB },
    tAs: { value: tAs }, tPa: { value: tPa }, tGr: { value: tGr }, tCo: { value: tCo }, tDi: { value: tDi },
    lumA: { value: new THREE.Vector3(L.asphalt, L.paving, L.grass) },
    lumB: { value: new THREE.Vector2(L.concrete, L.dirt) },
    satLum: { value: L.satellite }, lotLum: { value: L.lot },
  };
  const m = new THREE.MeshStandardMaterial({ map: sat, roughness: 0.96, metalness: 0 });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vWPos;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvWPos = (modelMatrix * vec4(transformed, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
        varying vec3 vWPos;
        uniform sampler2D splatA, splatB, detail, tAs, tPa, tGr, tCo, tDi;
        uniform vec3 lumA; uniform vec2 lumB; uniform float satLum, lotLum; uniform vec4 gb;
        float lum3(vec3 c){ return dot(c, vec3(0.2126, 0.7152, 0.0722)); }`)
      .replace('#include <map_fragment>', `
        vec2 gUv = vec2((vWPos.x - gb.x) / gb.z, (vWPos.z + gb.y) / gb.w);
        vec3 sat = texture2D(map, gUv).rgb;
        vec3 sA = texture2D(splatA, gUv).rgb;
        vec3 sB = texture2D(splatB, gUv).rgb;
        vec4 dt = texture2D(detail, gUv);
        vec2 w = vec2(vWPos.x, -vWPos.z);
        vec3 cAs = texture2D(tAs, w / 2.5).rgb;
        vec3 cPa = texture2D(tPa, w / 1.8).rgb;
        vec3 cGr = texture2D(tGr, w / 2.0).rgb * 0.6 + texture2D(tGr, w / 6.3).rgb * 0.4;
        vec3 cCo = texture2D(tCo, w / 2.0).rgb;
        vec3 cDi = texture2D(tDi, w / 1.3).rgb * 0.5 + texture2D(tDi, w / 4.1).rgb * 0.5;
        // Brightness follows the satellite, compressed: the photo already has tree shadows
        // and the scene casts its own, so dark patches are lifted.
        float b = clamp(sqrt(max(lum3(sat), 0.001) / satLum), 0.75, 1.3);
        vec3 hue = sat / max(lum3(sat), 0.002);
        // unmapped ground: real grass or soil texture chosen by the satellite colour
        float green = smoothstep(-0.005, 0.03, sat.g - max(sat.r, sat.b));
        vec3 grass = cGr * b * (0.12 / lumA.z);
        vec3 soil = mix(cDi, lum3(cDi) * hue, 0.3) * b * (0.13 / lumB.y);
        vec3 col = mix(soil, grass, green);
        col = mix(col, grass, sB.g > 0.5 ? 0.0 : sA.b);
        col = mix(col, mix(cAs * 1.2, sat * lum3(cAs) / lumA.x, 0.35), sA.r);
        col = mix(col, lum3(cCo) * hue * (0.16 / lumB.x) * b, sB.r);
        col = mix(col, lum3(cGr) * hue * (0.1 / lumA.z) * b, sB.g);
        col = mix(col, cPa * b * (0.11 / lumA.y), sA.g);
        // parking lots: stall lines and parked cars are geometry now, so the photo gives
        // way to clean asphalt; only bright beige patches (islands not rebuilt) keep the
        // photo, while white cars in the photo (bright but colourless) disappear
        vec3 lotCol = cAs * (lotLum / lumA.x) * 1.1;
        float beige = smoothstep(0.12, 0.25, ((sat.r + sat.g) * 0.5 - sat.b) / max(lum3(sat), 0.01));
        col = mix(col, mix(lotCol, col, smoothstep(0.14, 0.26, lum3(sat)) * beige), dt.r);
        // paved courtyards and plazas that the map leaves out (alpha of ground_detail.png):
        // pavers in the colour of the photo
        float plaza = clamp((1.0 - dt.a) * 2.0, 0.0, 1.0);
        col = mix(col, mix(cPa, lum3(cPa) * hue, 0.45) * b * (0.11 / lumA.y), plaza);
        float far = smoothstep(90.0, 380.0, length(vWPos - cameraPosition));
        col = mix(col, sat, far);
        diffuseColor.rgb *= col;`);
  };
  groundMat = m;
  const ground = new THREE.Mesh(g, m);
  ground.receiveShadow = true;
  scene.add(ground);

  // plain surroundings beyond the modelled area
  const outer = new THREE.Shape([new THREE.Vector2(-5000, -5000), new THREE.Vector2(5000, -5000), new THREE.Vector2(5000, 5000), new THREE.Vector2(-5000, 5000)]);
  outer.holes.push(new THREE.Path([new THREE.Vector2(XMIN, YMIN), new THREE.Vector2(XMIN, YMAX), new THREE.Vector2(XMAX, YMAX), new THREE.Vector2(XMAX, YMIN)]));
  const og = new THREE.ShapeGeometry(outer);
  og.rotateX(-Math.PI / 2);
  scene.add(new THREE.Mesh(og, new THREE.MeshStandardMaterial({ color: 0x8b8370, roughness: 1 })));
}

// ------------------------------------------------------------------ buildings and fence
cityG.scene.traverse((o) => {
  if (!o.isMesh) return;
  o.castShadow = true;
  o.receiveShadow = true;
  const m = o.material;
  if (m.map) m.map.anisotropy = maxAniso;
  if (m.name === 'ground_raised') {
    o.material = groundMat; // walkway tops: same shader and photo as the flat ground
  } else if (m.name === 'lot_paint' || m.name === 'floor_mark') {
    m.polygonOffset = true; m.polygonOffsetFactor = -2; m.polygonOffsetUnits = -2;
    o.castShadow = false;
  } else if (m.name === 'pond_water') {
    m.roughness = 0.05; m.metalness = 0.4; m.envMapIntensity = 1.4;
  } else if (m.name === 'steel_blue' || m.name === 'rail_yellow') {
    m.metalness = 0.3; m.roughness = 0.45;
  } else if (m.name === 'roof_satellite') {
    m.map = sat; m.color.set(0xffffff); m.roughness = 0.92; m.metalness = 0; m.needsUpdate = true;
  } else if (m.name === 'window_band') {
    m.roughness = 0.1; m.metalness = 0.55; m.envMapIntensity = 1.5;
  } else if (m.name === 'fence_bars' && !m.userData.ready) {
    m.alphaTest = 0.5; m.transparent = false; m.depthWrite = true; m.side = THREE.DoubleSide;
    keepCoverage(m, 256);
    m.userData.ready = true;
  }
});
scene.add(cityG.scene);

// ------------------------------------------------------------------ collision grid
const CELL = 16;
const grid = new Map();
const cellKey = (x, y) => `${Math.floor(x / CELL)},${Math.floor(y / CELL)}`;
function addObstacle(o, minx, miny, maxx, maxy) {
  for (let i = Math.floor((minx - 1) / CELL); i <= Math.floor((maxx + 1) / CELL); i++) {
    for (let j = Math.floor((miny - 1) / CELL); j <= Math.floor((maxy + 1) / CELL); j++) {
      const k = `${i},${j}`;
      if (!grid.has(k)) grid.set(k, []);
      grid.get(k).push(o);
    }
  }
}
function pip(x, y, r) {
  let c = false;
  for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const [xi, yi] = r[i], [xj, yj] = r[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) c = !c;
  }
  return c;
}
function segDist(x, y, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const t = Math.max(0, Math.min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1)));
  return Math.hypot(x - a[0] - t * dx, y - a[1] - t * dy);
}
function addPoly(rings) {
  const xs = rings[0].map((p) => p[0]), ys = rings[0].map((p) => p[1]);
  addObstacle({ t: 'poly', rings }, Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys));
}
// rectangle of length L along heading h and width W, centred on (x, y)
function rect(x, y, h, L, W) {
  const c = Math.cos(h), s = Math.sin(h);
  return [[1, 1], [-1, 1], [-1, -1], [1, -1]].map(([a, b]) => [x + (c * a * L - s * b * W) / 2, y + (s * a * L + c * b * W) / 2]);
}
// A blocks bring their own outline (c) without the open corridor, so the walker can enter it
for (const b of V.buildings) addPoly(b.c ? [b.c] : [b.o, ...b.k]);
const DT = V.details;
for (const ring of DT.walls) addPoly([ring]); // corridor columns and stairs
for (const [x, y, h, w, d] of DT.planters) addPoly([rect(x, y, h, w + 0.1, d + 0.1)]);
if (DT.monument) {
  const [x, y, r] = DT.monument;
  addObstacle({ t: 'c', x, y, r }, x - r, y - r, x + r, y + r);
}
for (const line of V.fence) {
  for (let i = 0; i < line.length - 1; i++) {
    const a = line[i], b = line[i + 1];
    addObstacle({ t: 'seg', a, b }, Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.max(a[0], b[0]), Math.max(a[1], b[1]));
  }
}
function blocked(x, y, r = 0.35) {
  if (x < XMIN + 2 || x > XMAX - 2 || y < YMIN + 2 || y > YMAX - 2) return true;
  const list = grid.get(cellKey(x, y));
  if (!list) return false;
  for (const o of list) {
    if (o.t === 'poly') {
      if (pip(x, y, o.rings[0]) && !o.rings.slice(1).some((h) => pip(x, y, h))) return true;
      for (const ring of o.rings) for (let i = 0; i < ring.length; i++) if (segDist(x, y, ring[i], ring[(i + 1) % ring.length]) < r) return true;
    } else if (o.t === 'seg') {
      if (segDist(x, y, o.a, o.b) < r + 0.15) return true;
    } else if (Math.hypot(x - o.x, y - o.y) < r + o.r) return true;
  }
  return false;
}

// ------------------------------------------------------------------ trees (instanced)
// Alpha-tested foliage vanishes at a distance because mipmaps average its alpha away.
// Scale alpha up with the mip level so crowns keep their coverage when seen from far.
function keepCoverage(m, size) {
  m.onBeforeCompile = (sh) => {
    sh.fragmentShader = sh.fragmentShader.replace('#include <alphatest_fragment>', `
      vec2 tdx = dFdx(vMapUv * ${size.toFixed(1)}), tdy = dFdy(vMapUv * ${size.toFixed(1)});
      float lod = max(0.0, 0.5 * log2(max(dot(tdx, tdx), dot(tdy, tdy))));
      diffuseColor.a *= 1.0 + lod * 0.35;
      #include <alphatest_fragment>`);
  };
  m.needsUpdate = true;
}

assetsG.scene.updateMatrixWorld(true);
function parts(name) {
  const root = assetsG.scene.getObjectByName(name);
  const out = [];
  root.traverse((o) => {
    if (!o.isMesh) return;
    const g = o.geometry.clone();
    g.applyMatrix4(o.matrixWorld);
    const m = o.material;
    if (m.name.startsWith('leaves') && !m.userData.ready) {
      m.alphaTest = 0.45; m.transparent = false; m.depthWrite = true; m.side = THREE.DoubleSide; m.roughness = 0.85;
      keepCoverage(m, 512);
      m.userData.ready = true;
    }
    if (m.map) m.map.anisotropy = maxAniso;
    out.push({ g, m });
  });
  return out;
}
const dummy = new THREE.Object3D();
const tint = new THREE.Color();
['tree_conifer', 'tree_broad', 'tree_jacaranda'].forEach((name, s) => {
  const rows = TR.trees.filter((t) => t[4] === s);
  if (!rows.length) return;
  for (const { g, m } of parts(name)) {
    const im = new THREE.InstancedMesh(g, m, rows.length);
    im.castShadow = true;
    im.receiveShadow = true;
    const bark = m.name === 'bark';
    rows.forEach((t, i) => {
      const [x, y, h, r] = t;
      dummy.position.set(x, 0, -y);
      dummy.rotation.set(0, rand(i * 3 + s) * Math.PI * 2, 0);
      // trunks get their own girth from the tree height (unit trunk base radius is 0.07)
      const k = bark ? (0.09 + 0.011 * h) / 0.07 : r;
      dummy.scale.set(k, h, k);
      dummy.updateMatrix();
      im.setMatrixAt(i, dummy.matrix);
      const shade = 0.78 + rand(i * 7 + s) * 0.4;
      tint.setRGB(shade * (0.94 + rand(i + 11) * 0.12), shade, shade * (0.9 + rand(i + 5) * 0.12));
      im.setColorAt(i, tint);
    });
    im.instanceMatrix.needsUpdate = true;
    scene.add(im);
  }
});
for (const [x, y, , r] of TR.trees) {
  const o = { t: 'c', x, y, r: Math.max(0.15, 0.07 * r) };
  addObstacle(o, x - 1, y - 1, x + 1, y + 1);
}

// ------------------------------------------------------------------ street furniture (instanced)
// From 03d_details.py, one list per model of [x, y, heading, base height]; the heading
// turns the model's +X axis. Shrubs grow in the planters, scaled like the trees.
const FOOT = { bench: [1.8, 0.6], recycling: [3.1, 0.6] };
const ROUND = { lamp: 0.1, sign_post: 0.1, chess_table: 1.05 };
for (const [name, rows] of Object.entries(DT.props)) {
  if (!rows.length) continue;
  for (const { g, m } of parts(name)) {
    if (m.name === 'iron_blue') { m.metalness = 0.35; m.roughness = 0.45; }
    if (m.name === 'lamp_glass') { m.emissive.set(0xfff4dd); m.emissiveIntensity = 0.25; }
    const im = new THREE.InstancedMesh(g, m, rows.length);
    im.castShadow = true;
    im.receiveShadow = true;
    rows.forEach(([x, y, h, z], i) => {
      dummy.position.set(x, z, -y);
      dummy.rotation.set(0, h, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      im.setMatrixAt(i, dummy.matrix);
    });
    scene.add(im);
  }
  for (const [x, y, h] of rows) {
    if (ROUND[name]) addObstacle({ t: 'c', x, y, r: ROUND[name] }, x - 2, y - 2, x + 2, y + 2);
    else addPoly([rect(x, y, h, ...FOOT[name])]);
  }
}
for (const { g, m } of parts('shrub')) {
  const im = new THREE.InstancedMesh(g, m, DT.shrubs.length);
  im.castShadow = true;
  im.receiveShadow = true;
  DT.shrubs.forEach(([x, y, z, r, h], i) => {
    dummy.position.set(x, z, -y);
    dummy.rotation.set(0, rand(i * 5) * Math.PI * 2, 0);
    dummy.scale.set(r, h, r);
    dummy.updateMatrix();
    im.setMatrixAt(i, dummy.matrix);
    const shade = 0.8 + rand(i * 13) * 0.35;
    im.setColorAt(i, tint.setRGB(shade * 0.95, shade, shade * 0.9));
  });
  scene.add(im);
}

// ------------------------------------------------------------------ parked cars (instanced)
// One car in 60 % of the stalls found in the photo: [x, y, heading, model, colour].
const CAR_MODELS = ['car_sedan', 'car_hatch', 'car_suv'];
const CAR_SIZE = [[4.45, 1.76], [3.95, 1.7], [4.6, 1.85]];
CAR_MODELS.forEach((name, mi) => {
  const rows = V.cars.filter((c) => c[3] === mi);
  if (!rows.length) return;
  for (const { g, m } of parts(name)) {
    if (m.name === 'car_paint') { m.metalness = 0.25; m.roughness = 0.32; m.envMapIntensity = 1.3; }
    if (m.name === 'car_glass') { m.metalness = 0.6; m.roughness = 0.06; m.envMapIntensity = 1.6; }
    const im = new THREE.InstancedMesh(g, m, rows.length);
    im.castShadow = true;
    im.receiveShadow = true;
    rows.forEach(([x, y, h, , col], i) => {
      dummy.position.set(x, 0, -y);
      dummy.rotation.set(0, h, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      im.setMatrixAt(i, dummy.matrix);
      if (m.name === 'car_paint') im.setColorAt(i, tint.setHex(col));
    });
    scene.add(im);
  }
});
for (const [x, y, h, mi] of V.cars) {
  const [L, W] = CAR_SIZE[mi];
  addPoly([rect(x, y, h, L + 0.2, W + 0.1)]);
}

// ------------------------------------------------------------------ 3D grass around the walker
// A disc of grass tufts follows the camera on a world-fixed grid, so tufts stay put as you
// walk. Each tuft reads ground_detail.png (G: density, B: green or dry) and the photo for
// its brightness, so the grass matches the ground it grows on. Fewer tufts on phones.
const grass = (() => {
  const S = coarse ? 0.55 : 0.42, RAD = coarse ? 16 : 26;
  const pos = [], tip = [], nrm = [];
  for (let b = 0; b < 7; b++) { // one tuft: 7 tapered, leaning blades of unit height
    const a = rand(b * 3.1 + 0.4) * Math.PI * 2, r = 0.03 + rand(b + 10.7) * 0.12;
    const f = rand(b + 20.3) * Math.PI, lean = 0.12 + rand(b + 30.9) * 0.25, h = 0.7 + rand(b + 40.1) * 0.3;
    const P = (side, y, k) => [Math.cos(a) * r + Math.cos(f) * 0.016 * side * k + Math.cos(a) * lean * y * y, y * h,
      Math.sin(a) * r + Math.sin(f) * 0.016 * side * k + Math.sin(a) * lean * y * y];
    const v = [P(-1, 0, 1), P(1, 0, 1), P(1, 0.55, 0.7), P(-1, 0.55, 0.7), P(0, 1, 0)];
    for (const k of [0, 1, 2, 0, 2, 3, 3, 2, 4]) { pos.push(...v[k]); tip.push(v[k][1] / h); nrm.push(0, 1, 0); }
  }
  const geo = new THREE.InstancedBufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
  geo.setAttribute('tip', new THREE.Float32BufferAttribute(tip, 1));
  const n = Math.ceil(RAD / S), cells = [];
  for (let i = -n; i <= n; i++) for (let j = -n; j <= n; j++) if (Math.hypot(i, j) * S < RAD) cells.push(i, j);
  geo.setAttribute('cell', new THREE.InstancedBufferAttribute(new Float32Array(cells), 2));
  geo.instanceCount = cells.length / 2;
  const U = { uCenter: { value: new THREE.Vector2() }, uTime: { value: 0 }, uDetail: { value: detail },
    uSat: { value: sat }, gb: { value: GB }, satLum: { value: V.groundLum.satellite } };
  const f = (v) => v.toFixed(3);
  const m = new THREE.MeshLambertMaterial({ side: THREE.DoubleSide });
  m.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, U);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', `#include <common>
        attribute vec2 cell; attribute float tip;
        uniform vec2 uCenter; uniform float uTime, satLum; uniform sampler2D uDetail, uSat; uniform vec4 gb;
        varying vec3 vGrass;
        float h21(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }`)
      .replace('#include <beginnormal_vertex>', 'vec3 objectNormal = vec3(0.0, 1.0, 0.0);')
      .replace('#include <begin_vertex>', `
        vec2 ci = floor(uCenter / ${f(S)}) + cell;
        vec2 wp = (ci + vec2(h21(ci), h21(ci + 17.3))) * ${f(S)}; // world x, z
        vec2 duv = vec2((wp.x - gb.x) / gb.z, (wp.y + gb.y) / gb.w);
        vec3 det = texture2D(uDetail, duv).rgb;
        float keep = step(h21(ci + 5.1), det.g * 1.15);
        float fade = 1.0 - smoothstep(${f(RAD * 0.6)}, ${f(RAD)}, length(wp - uCenter));
        float hgt = mix(0.1, 0.34, det.g) * (0.65 + 0.7 * h21(ci + 9.7)) * keep * fade;
        float ang = h21(ci + 3.3) * 6.2832, ca = cos(ang), sa = sin(ang);
        vec3 p = position;
        // absent tufts collapse to a point (scaling only the height would leave the
        // leaning blades lying flat on the ground)
        p.xz = mat2(ca, sa, -sa, ca) * p.xz * (0.8 + 0.5 * h21(ci + 1.9)) * keep * fade;
        p.y *= hgt;
        float sway = sin(uTime * 1.7 + wp.x * 0.35 + wp.y * 0.21) * 0.5 + sin(uTime * 2.9 + wp.x * 0.8) * 0.25;
        p.xz += vec2(0.7, 0.35) * sway * tip * tip * hgt * 0.35;
        vec3 transformed = vec3(wp.x + p.x, p.y, wp.y + p.z);
        vec3 s = texture2D(uSat, duv).rgb;
        float b = clamp(sqrt(max(dot(s, vec3(0.2126, 0.7152, 0.0722)), 0.001) / satLum), 0.7, 1.25);
        vGrass = mix(vec3(0.46, 0.38, 0.2), vec3(0.2, 0.27, 0.09), det.b) * b * mix(0.6, 1.15, tip);`);
    sh.fragmentShader = sh.fragmentShader
      // both faces of a blade are lit as if facing up (no flipped normal on the back face)
      .replace('#include <common>', '#include <common>\n#undef DOUBLE_SIDED\nvarying vec3 vGrass;')
      .replace('#include <color_fragment>', 'diffuseColor.rgb *= vGrass;');
  };
  const mesh = new THREE.Mesh(geo, m);
  mesh.frustumCulled = false;
  mesh.receiveShadow = true;
  mesh.visible = false;
  scene.add(mesh);
  return { mesh, U, tufts: geo.instanceCount };
})();

// ------------------------------------------------------------------ labels and building list
const labels = V.labels.map((l) => {
  const el = document.createElement('div');
  el.className = 'lbl';
  el.textContent = l.name;
  document.body.appendChild(el);
  return { ...l, el, v: new THREE.Vector3(l.x, l.h + 2.2, -l.y) };
});
const sel = $('#goto');
[...V.labels].sort((a, b) => a.name.localeCompare(b.name, 'es', { numeric: true })).forEach((l) => {
  const o = document.createElement('option');
  o.value = l.name;
  o.textContent = l.name;
  sel.appendChild(o);
});

// ------------------------------------------------------------------ navigation state
let mode = 'air';
const pos = new THREE.Vector2(0, 0); // walker position, world x/y
let yaw = 0, pitch = 0, bob = 0;
const keys = {};
const joy = { x: 0, y: 0, run: false };
let goal = null; // auto-walk destination after a tap or double-click
const marker = new THREE.Mesh(
  new THREE.RingGeometry(0.32, 0.5, 40).rotateX(-Math.PI / 2),
  new THREE.MeshBasicMaterial({ color: 0xffc533, transparent: true, opacity: 0.95, depthWrite: false }),
);
marker.renderOrder = 3;
marker.visible = false;
scene.add(marker);
function clearGoal() { goal = null; marker.visible = false; }

const controls = new MapControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.maxPolarAngle = 1.38;
controls.minDistance = 25;
controls.maxDistance = 1300;
controls.screenSpacePanning = false;
camera.position.set(-330, 300, 420);
controls.target.set(-120, 0, -20);
controls.update();

function freeSpot(x, y) {
  if (!blocked(x, y)) return [x, y];
  for (let r = 1; r < 60; r += 1) {
    for (let a = 0; a < 16; a++) {
      const px = x + Math.cos((a / 16) * Math.PI * 2) * r, py = y + Math.sin((a / 16) * Math.PI * 2) * r;
      if (!blocked(px, py)) return [px, py];
    }
  }
  return [x, y];
}

function setMode(m) {
  mode = m;
  $('#b-walk').setAttribute('aria-pressed', m === 'walk');
  $('#b-air').setAttribute('aria-pressed', m === 'air');
  controls.enabled = m === 'air';
  clearGoal();
  look = null;
  if (joyId === null) joyHome();
  $('#joy').style.display = m === 'walk' && coarse ? 'block' : 'none';
  if (m === 'air' && document.pointerLockElement) document.exitPointerLock();
  shadowBox(m === 'walk' ? 95 : 260);
  grass.mesh.visible = m === 'walk';
  hint();
}

function walkTo(x, y, faceX, faceY) {
  [x, y] = freeSpot(x, y);
  pos.set(x, y);
  if (faceX !== undefined) yaw = Math.atan2(-(faceX - x), faceY - y);
  pitch = 0;
  setMode('walk');
}

function airTo(x, y, dist = 160) {
  const dir = camera.position.clone().sub(controls.target).normalize();
  if (dir.y < 0.35) dir.set(dir.x, 0.6, dir.z).normalize();
  controls.target.set(x, 0, -y);
  camera.position.copy(controls.target).addScaledVector(dir, dist);
  setMode('air');
}

function startPoint() {
  const lib = V.labels.find((l) => l.name.startsWith('Biblioteca')) || V.labels[0];
  let best = null;
  for (const p of V.paths) {
    for (const [x, y] of p.p) {
      const d = Math.hypot(x - lib.x, y - lib.y);
      if (d > 22 && d < 70 && !blocked(x, y) && (!best || d < best.d)) best = { x, y, d };
    }
  }
  return best ? [best.x, best.y, lib.x, lib.y] : [lib.x, lib.y - 40, lib.x, lib.y];
}

$('#b-walk').addEventListener('click', () => {
  if (mode === 'walk') return;
  const t = controls.target;
  const fromAbove = camera.position.distanceTo(t) < 400 && Math.hypot(t.x, t.z) > 1;
  if (fromAbove && !blocked(t.x, -t.z)) walkTo(t.x, -t.z, t.x + (t.x - camera.position.x), -t.z - (t.z - camera.position.z));
  else walkTo(...startPoint());
});
$('#b-air').addEventListener('click', () => { if (mode !== 'air') airTo(pos.x, pos.y, 140); });
sel.addEventListener('change', () => {
  const l = V.labels.find((q) => q.name === sel.value);
  if (!l) return;
  if (mode === 'air') { airTo(l.x, l.y, 120); return; }
  for (let d = 18; d < 70; d += 4) {
    for (let a = 0; a < 12; a++) {
      const x = l.x + Math.cos((a / 12) * Math.PI * 2) * d, y = l.y + Math.sin((a / 12) * Math.PI * 2) * d;
      if (!blocked(x, y, 0.6)) { walkTo(x, y, l.x, l.y); sel.value = ''; return; }
    }
  }
});

addEventListener('keydown', (e) => {
  if (e.target === sel) return;
  keys[e.code] = true;
  if (e.code === 'KeyV') (mode === 'walk' ? $('#b-air') : $('#b-walk')).click();
  if (mode === 'walk' && e.code.startsWith('Arrow')) e.preventDefault();
});
addEventListener('keyup', (e) => { keys[e.code] = false; });
addEventListener('blur', () => { for (const k in keys) keys[k] = false; });

// ------------------------------------------------------------------ input
// Mouse: click to look with the mouse (pointer lock) or drag; double-click the ground to go there.
// Touch, walking: the left half of the screen is a floating joystick (push past the rim to run),
// the right half drags to look, and a quick tap on the ground walks there on its own.
// Touch, aerial: one finger pans, two fingers zoom and turn, double tap drops you there.
const JOY_R = 60;
const joyEl = $('#joy'), knob = joyEl.firstElementChild;
const pick = new THREE.Raycaster();
const groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
const downs = new Map(); // pointerId -> where and when it went down, and whether it moved
let joyId = null, joyC = { x: 0, y: 0 }, look = null, lastTap = null, lastClick = null, lastDrop = 0;

function joyPlace(x, y) {
  joyC = { x, y };
  joyEl.style.transform = `translate(${x - JOY_R}px, ${y - JOY_R}px)`;
}
function joyHome() {
  joyPlace(24 + JOY_R, innerHeight - (innerHeight < 500 ? 24 : 96) - JOY_R);
  knob.style.transform = '';
  joyEl.classList.remove('on', 'run');
  joy.x = joy.y = 0; joy.run = false;
}
function joyMove(e) {
  let dx = (e.clientX - joyC.x) / JOY_R, dy = (e.clientY - joyC.y) / JOY_R;
  let l = Math.hypot(dx, dy);
  if (l > 1.7) { // drag the base along so turning while running stays responsive
    joyPlace(e.clientX - (dx / l) * 1.7 * JOY_R, e.clientY - (dy / l) * 1.7 * JOY_R);
    dx = (dx / l) * 1.7; dy = (dy / l) * 1.7; l = 1.7;
  }
  joy.run = l > 1.25;
  if (l > 1) { dx /= l; dy /= l; }
  joy.x = dx; joy.y = -dy;
  knob.style.transform = `translate(${dx * 34}px, ${dy * 34}px)`;
  joyEl.classList.toggle('run', joy.run);
}

function rayAt(cx, cy) {
  pick.setFromCamera(new THREE.Vector2((cx / innerWidth) * 2 - 1, -(cy / innerHeight) * 2 + 1), camera);
  return pick;
}
// drop from the aerial view to walk at a point on the ground
function dropIn(cx, cy) {
  const r = rayAt(cx, cy).ray, hit = new THREE.Vector3();
  if (!r.intersectPlane(groundPlane, hit)) return;
  lastDrop = performance.now();
  walkTo(hit.x, -hit.z, hit.x + r.direction.x, -hit.z - r.direction.z);
}
// walk on your own to the point on the ground under (cx, cy)
function goTo(cx, cy) {
  const r = rayAt(cx, cy), hit = new THREE.Vector3();
  if (!r.ray.intersectPlane(groundPlane, hit)) return; // tapped the sky
  const d = r.ray.origin.distanceTo(hit);
  if (d > 220) return;
  r.far = d;
  const wall = r.intersectObject(cityG.scene, true)[0];
  if (wall) { // tapped a facade: stop just in front of it
    const back = r.ray.direction.clone().setY(0).normalize();
    hit.copy(wall.point).addScaledVector(back, -1.2).setY(0);
  }
  goal = { x: hit.x, y: -hit.z, stuck: 0 };
  marker.position.set(hit.x, 0.05, hit.z);
  marker.visible = true;
}

canvas.addEventListener('pointerdown', (e) => {
  downs.set(e.pointerId, { x: e.clientX, y: e.clientY, t: performance.now(), moved: false });
  if (mode !== 'walk' || document.pointerLockElement) return;
  if (e.pointerType === 'touch' && joyId === null && e.clientX < innerWidth * 0.5) {
    joyId = e.pointerId;
    joyPlace(e.clientX, e.clientY);
    joyEl.style.display = 'block';
    joyEl.classList.add('on');
    joyMove(e);
  } else if (!look) {
    look = { id: e.pointerId, x: e.clientX, y: e.clientY };
  }
});
addEventListener('pointermove', (e) => {
  const d = downs.get(e.pointerId);
  if (d && !d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) > 10) d.moved = true;
  if (e.pointerId === joyId) { joyMove(e); return; }
  if (!look || e.pointerId !== look.id) return;
  const k = e.pointerType === 'touch' ? 0.0055 : 0.004;
  yaw += (e.clientX - look.x) * k;
  pitch = Math.max(-1.35, Math.min(1.35, pitch + (e.clientY - look.y) * k));
  look.x = e.clientX; look.y = e.clientY;
});
function pointerEnd(e) {
  const d = downs.get(e.pointerId);
  downs.delete(e.pointerId);
  if (e.pointerId === joyId) { joyId = null; joyHome(); if (!coarse || mode !== 'walk') joyEl.style.display = 'none'; }
  if (look && e.pointerId === look.id) look = null;
  if (e.type !== 'pointerup' || e.pointerType !== 'touch' || !d || d.moved || performance.now() - d.t > 300) return;
  // a clean tap
  if (mode === 'walk') { goTo(e.clientX, e.clientY); return; }
  const now = performance.now();
  if (lastTap && now - lastTap.t < 380 && Math.hypot(e.clientX - lastTap.x, e.clientY - lastTap.y) < 40) {
    lastTap = null;
    dropIn(e.clientX, e.clientY);
  } else lastTap = { t: now, x: e.clientX, y: e.clientY };
}
addEventListener('pointerup', pointerEnd);
addEventListener('pointercancel', pointerEnd);

canvas.addEventListener('click', (e) => {
  if (mode !== 'walk' || coarse || e.pointerType === 'touch' || document.pointerLockElement) return;
  lastClick = { x: e.clientX, y: e.clientY, t: performance.now() };
  try { const p = canvas.requestPointerLock(); if (p && p.catch) p.catch(() => {}); } catch { /* drag still works */ }
});
canvas.addEventListener('dblclick', (e) => {
  const now = performance.now();
  if (now - lastDrop < 600) return; // a touch double tap already handled it
  if (mode === 'air') { dropIn(e.clientX, e.clientY); return; }
  if (!document.pointerLockElement) { goTo(e.clientX, e.clientY); return; }
  // locked: the first click of this double-click just engaged the lock, so use where it was
  if (lastClick && now - lastClick.t < 700) goTo(lastClick.x, lastClick.y);
  else goTo(innerWidth / 2, innerHeight / 2);
});
document.addEventListener('pointerlockchange', () => {
  $('#cross').style.display = document.pointerLockElement === canvas ? 'block' : 'none';
  hint();
});
document.addEventListener('mousemove', (e) => {
  if (document.pointerLockElement !== canvas || mode !== 'walk') return;
  yaw -= e.movementX * 0.0022;
  pitch = Math.max(-1.35, Math.min(1.35, pitch - e.movementY * 0.0022));
});
addEventListener('resize', () => { if (joyId === null) joyHome(); });
joyHome();

let hintT = 0;
function hint() {
  const h = $('#hint');
  if (mode === 'air') {
    h.innerHTML = coarse
      ? 'Un dedo mueve el mapa; dos dedos acercan y giran. <b>Toca dos veces</b> el suelo para caminar ahí.'
      : 'Arrastra para mover, clic derecho para girar, rueda para acercar. <b>Doble clic</b> en el suelo para caminar ahí.';
  } else if (coarse) {
    h.innerHTML = '<b>Toca el suelo</b> para ir ahí. Izquierda: arrastra para caminar (más allá del círculo, corres). Derecha: arrastra para mirar.';
  } else if (document.pointerLockElement === canvas) {
    h.innerHTML = '<kbd>W A S D</kbd> caminar · <kbd>Shift</kbd> correr · <b>doble clic</b> ir a la mira · <kbd>V</kbd> vista aérea · <kbd>Esc</kbd> soltar el mouse';
  } else {
    h.innerHTML = '<b>Haz clic en la vista</b> para mirar con el mouse, o arrastra. <kbd>W A S D</kbd> o flechas para caminar; <b>doble clic</b> en el suelo para ir ahí.';
  }
  h.classList.remove('fade');
  clearTimeout(hintT);
  if (coarse) hintT = setTimeout(() => h.classList.add('fade'), 9000);
}

// ------------------------------------------------------------------ minimap
const mini = $('#mini');
const mctx = mini.getContext('2d');
const miniImg = new Image();
miniImg.onload = () => drawMini();
miniImg.src = 'textures/satellite_small.jpg';
function drawMini() {
  const W = mini.width, H = mini.height;
  if (miniImg.complete && miniImg.naturalWidth) mctx.drawImage(miniImg, 0, 0, W, H);
  mctx.strokeStyle = 'rgba(255,255,255,.75)';
  mctx.lineWidth = 2;
  mctx.beginPath();
  V.campus.forEach(([x, y], i) => { const px = ((x - XMIN) / GW) * W, py = ((YMAX - y) / GH) * H; i ? mctx.lineTo(px, py) : mctx.moveTo(px, py); });
  mctx.closePath();
  mctx.stroke();
  let x, y, dx, dy;
  if (mode === 'walk') { x = pos.x; y = pos.y; dx = -Math.sin(yaw); dy = Math.cos(yaw); }
  else {
    x = controls.target.x; y = -controls.target.z;
    const d = new THREE.Vector3().subVectors(controls.target, camera.position);
    const l = Math.hypot(d.x, d.z) || 1; dx = d.x / l; dy = -d.z / l;
  }
  const px = ((x - XMIN) / GW) * W, py = ((YMAX - y) / GH) * H;
  mctx.save();
  mctx.translate(px, py);
  mctx.rotate(Math.atan2(dx, dy));
  mctx.fillStyle = '#d59f0f';
  mctx.strokeStyle = '#002b7a';
  mctx.lineWidth = 3;
  mctx.beginPath();
  mctx.moveTo(0, -16); mctx.lineTo(10, 10); mctx.lineTo(0, 4); mctx.lineTo(-10, 10); mctx.closePath();
  mctx.stroke(); mctx.fill();
  mctx.restore();
}
mini.addEventListener('click', (e) => {
  const r = mini.getBoundingClientRect();
  const x = XMIN + ((e.clientX - r.left) / r.width) * GW;
  const y = YMAX - ((e.clientY - r.top) / r.height) * GH;
  if (mode === 'walk') walkTo(x, y); else airTo(x, y, Math.min(300, camera.position.distanceTo(controls.target)));
});

// ------------------------------------------------------------------ frame loop
const clock = new THREE.Clock();
const focus = new THREE.Vector3();
const tmp = new THREE.Vector3();
const occDir = new THREE.Vector3();
const ray = new THREE.Raycaster();
let miniT = 0, occT = 1;

// set a viewpoint from the console: fesView(x, y, headingDeg, pitchDeg); heading 0 = north, 90 = east
window.fesView = (x, y, heading = 0, pitchDeg = 0) => {
  walkTo(x, y);
  yaw = -THREE.MathUtils.degToRad(heading);
  pitch = THREE.MathUtils.degToRad(pitchDeg);
};
window.fesAir = (x, y, dist = 160) => airTo(x, y, dist);
window.fesState = () => ({ mode, x: +pos.x.toFixed(2), y: +pos.y.toFixed(2), heading: +(-THREE.MathUtils.radToDeg(yaw)).toFixed(1), goal });

const wrapAngle = (a) => Math.atan2(Math.sin(a), Math.cos(a));
function walk(dt) {
  const turn = (keys.ArrowLeft ? 1 : 0) - (keys.ArrowRight ? 1 : 0);
  yaw += turn * 1.8 * dt;
  const f = (keys.KeyW || keys.ArrowUp ? 1 : 0) - (keys.KeyS || keys.ArrowDown ? 1 : 0) + joy.y;
  const s = (keys.KeyD ? 1 : 0) - (keys.KeyA ? 1 : 0) + joy.x;
  const len = Math.hypot(f, s);
  if ((len > 0.05 || turn) && goal) clearGoal(); // any manual input takes over
  let dx = 0, dy = 0, sp = 0;
  if (len > 0.05) {
    const run = keys.ShiftLeft || keys.ShiftRight || joy.run;
    sp = (run ? 8.5 : 3.4) * Math.min(1, len) * dt; // joystick: speed follows how far it is pushed
    const k = sp / len, fx = -Math.sin(yaw), fy = Math.cos(yaw), rx = Math.cos(yaw), ry = Math.sin(yaw);
    dx = (fx * f + rx * s) * k; dy = (fy * f + ry * s) * k;
  } else if (goal) {
    const gx = goal.x - pos.x, gy = goal.y - pos.y, gl = Math.hypot(gx, gy);
    if (gl < 0.4) clearGoal();
    else {
      // face the way you go, unless a finger or the mouse is busy looking around
      if (!look) yaw += wrapAngle(Math.atan2(-gx, gy) - yaw) * Math.min(1, dt * 5);
      sp = Math.min(gl > 35 ? 7 : 3.8, gl * 2.5) * dt;
      dx = (gx / gl) * sp; dy = (gy / gl) * sp;
    }
  }
  if (sp > 0) {
    const x0 = pos.x, y0 = pos.y;
    if (!blocked(pos.x + dx, pos.y + dy)) pos.set(pos.x + dx, pos.y + dy);
    else if (!blocked(pos.x + dx, pos.y)) pos.x += dx;
    else if (!blocked(pos.x, pos.y + dy)) pos.y += dy;
    const moved = Math.hypot(pos.x - x0, pos.y - y0);
    if (goal) { // give up on a destination behind a wall
      goal.stuck = moved < sp * 0.25 ? goal.stuck + dt : 0;
      if (goal.stuck > 0.45) clearGoal();
    }
    bob += dt * (sp / dt > 5 ? 13 : 8.5) * Math.min(1, moved / Math.max(sp, 1e-6) + 0.2);
  }
  if (marker.visible) marker.scale.setScalar(1 + 0.18 * Math.sin(performance.now() / 140));
  camera.position.set(pos.x, EYE + Math.sin(bob) * 0.03, -pos.y);
  camera.rotation.set(pitch, yaw, 0, 'YXZ');
}

renderer.setAnimationLoop(() => {
  const dt = Math.min(clock.getDelta(), 0.05);
  if (mode === 'walk') walk(dt); else controls.update();

  sky.position.copy(camera.position);
  grass.U.uCenter.value.set(camera.position.x, camera.position.z);
  grass.U.uTime.value += dt;
  // keep the shadow box around what the viewer is looking at, snapped to texels to avoid shimmer
  if (mode === 'walk') camera.getWorldDirection(tmp).setY(0).normalize(), focus.set(camera.position.x + tmp.x * 45, 0, camera.position.z + tmp.z * 45);
  else focus.set(controls.target.x, 0, controls.target.z);
  const texel = (sc.right - sc.left) / sun.shadow.mapSize.x;
  focus.x = Math.round(focus.x / texel) * texel;
  focus.z = Math.round(focus.z / texel) * texel;
  sun.target.position.copy(focus);
  sun.position.copy(focus).addScaledVector(SUN_DIR, 420);

  const maxD = mode === 'walk' ? 110 : 520;
  occT += dt;
  const checkOcc = occT > 0.25;
  if (checkOcc) occT = 0;
  for (const l of labels) {
    const d = camera.position.distanceTo(l.v);
    tmp.copy(l.v).project(camera);
    if (d > maxD || tmp.z > 1 || Math.abs(tmp.x) > 1.1 || Math.abs(tmp.y) > 1.1) { l.el.style.display = 'none'; continue; }
    if (checkOcc) {
      ray.set(camera.position, occDir.subVectors(l.v, camera.position).normalize());
      ray.far = d - 4;
      l.hidden = ray.intersectObject(cityG.scene, true).length > 0;
    }
    if (l.hidden) { l.el.style.display = 'none'; continue; }
    l.el.style.display = 'block';
    l.el.style.opacity = String(Math.max(0.25, 1 - d / maxD));
    l.el.style.transform = `translate(${((tmp.x + 1) / 2) * innerWidth}px, ${((1 - tmp.y) / 2) * innerHeight}px) translate(-50%, -100%)`;
  }

  miniT += dt;
  if (miniT > 0.1) { miniT = 0; drawMini(); }
  renderer.render(scene, camera);
});

addEventListener('resize', () => {
  camera.aspect = innerWidth / innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(innerWidth, innerHeight);
});

hint();
const load = $('#load');
load.style.opacity = '0';
setTimeout(() => load.remove(), 600);
}
