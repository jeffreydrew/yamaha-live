// Web player: a rigged grand piano (piano.glb) plays back a baked performance (pieces/<name>.json)
// locked to its recording. Nothing is simulated here: every frame reads the audio clock and
// interpolates the baked key / hammer / damper / pedal keyframes and the wisps, so seeking can never drift.
//   index.html?piece=pemberley        optional &t=42.5 opens at that second (also handy for screenshots)
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';
import { createSmoke } from './smoke.js';
import { createIpad, parseNote } from './ipad.js';

const DEFAULT_PIECE = 'pemberley';
const $ = (id) => document.getElementById(id);
const ui = { start: $('start'), play: $('play'), status: $('status'), bar: $('bar'), toggle: $('toggle'),
  seek: $('seek'), time: $('time'), title: $('title'), hint: $('hint'), icoPlay: $('ico-play'), icoPause: $('ico-pause') };

const params = new URLSearchParams(location.search);
const asked = params.get('piece') || DEFAULT_PIECE;
const pieceName = /^[\w-]+$/.test(asked) ? asked : DEFAULT_PIECE;

// ------------------------------------------------------------------ scene
const canvas = $('view');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.0;
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x050507);
const camera = new THREE.PerspectiveCamera(38, 1, 0.05, 60);
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 0.5;
controls.maxDistance = 9;
controls.maxPolarAngle = Math.PI / 2 - 0.02;      // stay above the floor
controls.target.set(0.0, 0.95, 0.25);

// Black lacquer only reads as lacquer with something to reflect: a dark studio with a few tall strip
// softboxes, rendered once into a small prefiltered environment map (no HDR download).
function studioEnvironment() {
  const env = new THREE.Scene();
  const room = new THREE.Mesh(new THREE.BoxGeometry(16, 9, 16),
    new THREE.MeshBasicMaterial({ color: 0x17171d, side: THREE.BackSide }));
  room.position.y = 3.5;
  env.add(room);
  const strip = (x, z, w, h, colour, power, y = 2.2) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(colour).multiplyScalar(power), side: THREE.DoubleSide }));
    m.position.set(x, y, z);
    m.lookAt(0, 1, 0);
    env.add(m);
  };
  strip(-4.5, 4.0, 0.9, 4.5, 0xfff1dc, 14);        // key side, warm
  strip(4.8, 2.5, 0.7, 4.5, 0xffe6c4, 9);
  strip(5.0, -3.5, 0.6, 4.5, 0xcfd8ff, 7);         // cool strips behind
  strip(-5.0, -3.0, 0.6, 4.5, 0xcfd8ff, 6);
  strip(0.0, -6.5, 1.2, 4.0, 0xffffff, 4);
  strip(0.0, 6.5, 2.5, 1.2, 0xfff1dc, 3, 4.6);     // low fill from the audience side
  const top = new THREE.Mesh(new THREE.PlaneGeometry(3.5, 2.2),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(0xfff4e4).multiplyScalar(5), side: THREE.DoubleSide }));
  top.position.set(0.5, 7.2, 0.5);
  top.rotation.x = Math.PI / 2;
  env.add(top);
  const pmrem = new THREE.PMREMGenerator(renderer);
  const tex = pmrem.fromScene(env, 0.02).texture;
  pmrem.dispose();
  env.traverse((o) => { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
  return tex;
}
scene.environment = studioEnvironment();
scene.environmentIntensity = 1.6;
const keyLight = new THREE.DirectionalLight(0xfff0dc, 1.6);
keyLight.position.set(-2.5, 4.5, 3.5);
scene.add(keyLight);
const rim = new THREE.DirectionalLight(0xb9c8ff, 0.7);
rim.position.set(3, 3, -4);
scene.add(rim);

// a soft pool of light on the floor so the piano stands on something
const floor = new THREE.Mesh(new THREE.CircleGeometry(7, 48), new THREE.ShaderMaterial({
  uniforms: {},
  vertexShader: 'varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
  fragmentShader: `varying vec2 vP; void main(){ float r=length(vP-vec2(0.0,-0.6))/7.0;
    float f=pow(1.0-smoothstep(0.0,1.0,r),2.2); gl_FragColor=vec4(mix(vec3(0.020,0.020,0.027),vec3(0.16,0.14,0.12),f),1.0); }`,
}));
floor.rotation.x = -Math.PI / 2;
floor.position.y = -0.002;
scene.add(floor);

// ------------------------------------------------------------------ baked tracks
// data = [t_ms, value_permille, ...]; value 1000 = fully pressed
class Track {
  constructor(bone, data, fullAngle) {
    this.bone = bone; this.d = data; this.n = data.length / 2; this.i = 0;
    this.full = fullAngle / 1000; this.rest = bone.quaternion.clone(); this.last = NaN;
  }
  value(ms) {
    const d = this.d, n = this.n;
    if (!n || ms <= d[0]) return n ? d[1] : 0;
    if (ms >= d[2 * n - 2]) return d[2 * n - 1];
    let i = this.i;
    if (d[2 * i] > ms || i >= n - 1) {              // jumped backwards: binary search
      let lo = 0, hi = n - 1;
      while (hi - lo > 1) { const m = (lo + hi) >> 1; if (d[2 * m] <= ms) lo = m; else hi = m; }
      i = lo;
    } else {
      while (i < n - 2 && d[2 * i + 2] <= ms) i++;
    }
    this.i = i;
    const t0 = d[2 * i], t1 = d[2 * i + 2];
    return d[2 * i + 1] + (d[2 * i + 3] - d[2 * i + 1]) * ((ms - t0) / (t1 - t0));
  }
  apply(ms) {
    const v = this.value(ms);
    if (v === this.last) return;
    this.last = v;
    qx.setFromAxisAngle(X_AXIS, v * this.full);     // Blender: pose rotation_euler[0], the bone's local X
    this.bone.quaternion.copy(this.rest).multiply(qx);
  }
}
// a damper: slides along its bone's local Y (Blender: pose location[1]); data value 1000 = fully lifted
class LiftTrack extends Track {
  constructor(bone, data, lift) {
    super(bone, data, lift);
    this.pos = bone.position.clone();
    this.dir = new THREE.Vector3(0, 1, 0).applyQuaternion(bone.quaternion);
  }
  apply(ms) {
    const v = this.value(ms);
    if (v === this.last) return;
    this.last = v;
    this.bone.position.copy(this.pos).addScaledVector(this.dir, v * this.full);
  }
}
const X_AXIS = new THREE.Vector3(1, 0, 0), qx = new THREE.Quaternion();

// ------------------------------------------------------------------ loading
function fail(err) {
  console.error(err);
  ui.status.textContent = 'Could not load: ' + (err && err.message ? err.message : err);
}

async function load() {
  const gltfLoader = new GLTFLoader();
  const draco = new DRACOLoader();                 // piano.glb is Draco-compressed (decoder: ~250 kB, fetched once)
  draco.setDecoderPath('./vendor/three/examples/jsm/libs/draco/gltf/');
  draco.setDecoderConfig({ type: 'wasm' });
  gltfLoader.setDRACOLoader(draco);
  const [gltf, piece, noteText] = await Promise.all([
    gltfLoader.loadAsync('./piano.glb'),
    fetch(`./pieces/${pieceName}.json`).then((r) => {
      if (!r.ok) throw new Error(`piece "${pieceName}" not found`);
      return r.json();
    }),
    fetch('./note.md').then((r) => (r.ok ? r.text() : '')).catch(() => ''),   // optional: no note, no iPad
  ]);
  draco.dispose();

  const piano = gltf.scene;
  const keyBones = new Map(), hammerBones = new Map(), damperBones = new Map();
  const kinds = { Key: keyBones, Hammer: hammerBones, Damper: damperBones };
  let pedalBone = null;
  piano.traverse((o) => {
    if (o.isMesh) o.frustumCulled = false;         // skinned keys move; the model is always in view anyway
    const m = /^(Key|Hammer|Damper)_(\d{3})/.exec(o.name);
    if (m) kinds[m[1]].set(parseInt(m[2], 10), o);
    if (o.name === 'Pedal_Sustain') pedalBone = o;
  });
  scene.add(piano);
  const note = parseNote(noteText);
  const ipad = note.title || note.paras.length ? createIpad(note) : null;
  if (ipad) piano.add(ipad.object);
  piano.updateMatrixWorld(true);

  const tracks = [];
  for (const [midi, data] of Object.entries(piece.keys)) {
    const bone = keyBones.get(Number(midi));
    if (bone) tracks.push(new Track(bone, data, piece.keyPress));
  }
  if (pedalBone && piece.pedal.length) tracks.push(new Track(pedalBone, piece.pedal, piece.pedalPress));
  for (const [midi, [angle, data]] of Object.entries(piece.hammers || {})) {
    const bone = hammerBones.get(Number(midi));
    if (bone) tracks.push(new Track(bone, data, angle));
  }
  if (piece.dampers) {                             // its own key lifts a damper; the pedal lifts them all
    for (const midi of piece.dampers.notes) {
      const bone = damperBones.get(midi), data = piece.dampers.keys[midi] || piece.dampers.pedal;
      if (bone && data.length) tracks.push(new LiftTrack(bone, data, piece.dampers.lift));
    }
  }

  const keyX = new Map();
  const v = new THREE.Vector3();
  for (const [midi, bone] of keyBones) keyX.set(midi, bone.getWorldPosition(v).x);
  const smoke = createSmoke(piece, keyX);
  scene.add(smoke.object);

  const audio = new Audio();
  audio.preload = 'auto';
  audio.src = `./pieces/${piece.audio}`;
  return { piece, tracks, smoke, audio, ipad, note };
}

// ------------------------------------------------------------------ playback
function openNote(note) {
  const box = $('note');
  $('note-title').textContent = note.title;
  $('note-title').hidden = !note.title;
  const body = $('note-body');
  body.replaceChildren(...note.paras.map((p) => Object.assign(document.createElement('p'), { textContent: p })));
  box.hidden = false;
  $('note-close').focus();
}

function fmt(s) {
  s = Math.max(0, Math.floor(s));
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
}

function start({ piece, tracks, smoke, audio, ipad, note }) {
  const duration = () => (Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : piece.duration);
  document.title = piece.title;
  ui.title.textContent = piece.title;
  ui.seek.max = piece.duration;
  audio.addEventListener('loadedmetadata', () => { ui.seek.max = duration(); });

  // audio.currentTime only ticks every few tens of ms in some browsers. Run a clock from
  // performance.now() that is continuously pulled onto it: smooth between ticks, never drifting.
  let anchorT = 0, anchorP = 0, lastCt = -1;
  let preview = Math.min(Math.max(parseFloat(params.get('t')) || 0, 0), piece.duration) || null;   // ?t= : shown until playback starts
  const resync = () => { anchorT = audio.currentTime; anchorP = performance.now() / 1000; lastCt = audio.currentTime; };
  function clock() {
    if (preview !== null) return preview;
    const ct = audio.currentTime;
    if (audio.paused || audio.seeking || audio.ended) { resync(); return ct; }
    const p = performance.now() / 1000;
    let est = anchorT + (p - anchorP) * audio.playbackRate;
    if (ct !== lastCt) {
      lastCt = ct;
      const err = ct - est;
      if (Math.abs(err) > 0.1) est = ct; else est += err * 0.15;
      anchorT = est; anchorP = p;
    }
    return Math.min(Math.max(est, 0), duration());
  }
  for (const ev of ['play', 'playing', 'pause', 'seeked', 'seeking', 'ratechange', 'waiting', 'ended']) {
    audio.addEventListener(ev, () => { resync(); dirty = true; syncUi(); });
  }

  let dirty = true, scrubbing = false, idleTimer = 0;
  const syncUi = () => {
    ui.icoPlay.hidden = !audio.paused;
    ui.icoPause.hidden = audio.paused;
    if (audio.ended) { ui.start.hidden = false; ui.bar.classList.add('idle'); }
  };
  const wake = () => {
    if (!ui.start.hidden) return;
    ui.bar.classList.remove('idle');
    clearTimeout(idleTimer);
    idleTimer = setTimeout(() => { if (!audio.paused && !scrubbing) ui.bar.classList.add('idle'); }, 3500);
  };
  const play = () => {
    ui.start.hidden = true; ui.status.textContent = ''; ui.hint.style.opacity = 0.0;
    if (preview !== null) { audio.currentTime = preview; preview = null; }
    if (audio.ended) audio.currentTime = 0;
    audio.play().catch(fail);
    wake();
  };
  const toggle = () => (audio.paused ? play() : audio.pause());
  ui.play.addEventListener('click', play);
  ui.toggle.addEventListener('click', toggle);
  ui.seek.addEventListener('input', () => { scrubbing = true; preview = null; audio.currentTime = Number(ui.seek.value); dirty = true; wake(); });
  ui.seek.addEventListener('change', () => { scrubbing = false; });
  window.addEventListener('pointermove', wake, { passive: true });
  window.addEventListener('pointerdown', wake, { passive: true });
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && e.target === document.body || e.code === 'Space' && e.target === canvas) { e.preventDefault(); toggle(); }
    else if (e.code === 'ArrowRight') audio.currentTime = Math.min(duration(), audio.currentTime + 5);
    else if (e.code === 'ArrowLeft') audio.currentTime = Math.max(0, audio.currentTime - 5);
  });
  controls.addEventListener('change', () => { dirty = true; });

  // the iPad's screen is too small to read from the bench, so a tap on it opens the note full size.
  // A drag that happens to end on it is a look-around, not a tap.
  if (ipad) {
    const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
    let down = null;
    const over = (e) => {
      ndc.set((e.clientX / window.innerWidth) * 2 - 1, -(e.clientY / window.innerHeight) * 2 + 1);
      ray.setFromCamera(ndc, camera);
      return ray.intersectObject(ipad.hit, true).length > 0;
    };
    canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
    canvas.addEventListener('pointerup', (e) => {
      if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 6 && over(e)) openNote(note);
      down = null;
    });
    canvas.addEventListener('pointermove', (e) => { if (e.buttons === 0) canvas.style.cursor = over(e) ? 'pointer' : ''; });
  }

  function resize() {
    const w = window.innerWidth, h = window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    dirty = true;
  }
  window.addEventListener('resize', resize);
  // opening view: over the player's right shoulder; further back on a narrow (portrait) screen
  resize();
  const back = Math.min(Math.max(1.3 / camera.aspect, 1), 2.8);
  camera.position.copy(controls.target).add(new THREE.Vector3(1.55, 1.05, 2.25).multiplyScalar(back));
  controls.update();

  let shownSecond = -1;
  function frame() {
    requestAnimationFrame(frame);
    controls.update();                              // damping; fires 'change' while the view still moves
    const playing = !audio.paused && !audio.ended;
    if (!playing && !dirty) return;                 // paused and nothing changed: draw nothing
    dirty = false;
    const t = clock(), ms = t * 1000;
    for (let i = 0; i < tracks.length; i++) tracks[i].apply(ms);
    smoke.update(t, camera);
    renderer.render(scene, camera);
    if (!scrubbing) ui.seek.value = t;
    const sec = Math.floor(t);
    if (sec !== shownSecond) { shownSecond = sec; ui.time.textContent = fmt(t) + ' / ' + fmt(duration()); }
  }
  frame();

  ui.play.disabled = false;
  ui.status.textContent = '';
  window.__player = { audio, piece, tracks, smoke, camera, controls, renderer, clock, redraw: () => { dirty = true; } };   // for debugging in the console
}

load().then(start).catch(fail);
