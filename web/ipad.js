// An iPad resting on the music desk, its screen showing note.md. Built here rather than in the .glb
// so the note can be edited as plain text: the screen is a canvas texture drawn from the file.
// note.md format: an optional first line "# Title", then paragraphs separated by blank lines.
import * as THREE from 'three';

// 11" iPad Pro, portrait, in metres
const W = 0.1785, H = 0.2497, T = 0.0053, R = 0.012;
const BEZEL = 0.0062;
// Piano_MusicDesk (build_grand_piano.py): front face at local z = 0.014, the ledge top at local y = 0.012,
// leaned back 72 degrees about X, then moved to (0, -0.335, 0.972). Blender axes, Z up.
const DESK_TILT = THREE.MathUtils.degToRad(72);
const DESK_POS = new THREE.Vector3(0, -0.335, 0.972);

export function parseNote(text) {
  const lines = text.replace(/\r/g, '').split('\n');
  let title = '';
  if (lines.length && /^#\s+/.test(lines[0])) title = lines.shift().replace(/^#\s+/, '').trim();
  const paras = lines.join('\n').split(/\n\s*\n/).map((p) => p.replace(/\s*\n\s*/g, ' ').trim()).filter(Boolean);
  return { title, paras };
}

function roundedRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function wrap(ctx, text, maxW) {
  const out = [];
  let line = '';
  for (const word of text.split(/\s+/)) {
    const next = line ? line + ' ' + word : word;
    if (ctx.measureText(next).width > maxW && line) { out.push(line); line = word; } else line = next;
  }
  if (line) out.push(line);
  return out;
}

// the front of the iPad: black glass, a rounded screen, the note in a quiet dark-mode page
function drawScreen(note) {
  const px = 1400 / W;                              // canvas pixels per metre
  const cw = Math.round(W * px), ch = Math.round(H * px);
  const c = document.createElement('canvas');
  c.width = cw; c.height = ch;
  const ctx = c.getContext('2d');
  roundedRect(ctx, 0, 0, cw, ch, R * px);
  ctx.fillStyle = '#060607';
  ctx.fill();
  const b = BEZEL * px, sw = cw - 2 * b, sh = ch - 2 * b;
  roundedRect(ctx, b, b, sw, sh, (R - BEZEL * 0.7) * px);
  ctx.fillStyle = '#17161a';
  ctx.fill();

  const pad = sw * 0.09, maxW = sw - 2 * pad, top = b + pad, bottom = b + sh - pad;
  // shrink the type until the whole note fits on the screen
  for (let size = 46; size >= 14; size -= 2) {
    const lead = size * 1.45, titleSize = size * 1.5;
    ctx.font = `${size}px Georgia, "Times New Roman", serif`;
    const body = note.paras.map((p) => wrap(ctx, p, maxW));
    ctx.font = `${titleSize}px Georgia, "Times New Roman", serif`;
    const head = note.title ? wrap(ctx, note.title, maxW) : [];
    const height = head.length * titleSize * 1.25 + (head.length ? size * 1.4 : 0)
      + body.reduce((s, l) => s + l.length * lead, 0) + Math.max(0, body.length - 1) * size * 0.8;
    if (top + height > bottom && size > 14) continue;
    let y = top;
    ctx.textBaseline = 'top';
    ctx.fillStyle = '#f2c078';
    for (const l of head) { ctx.fillText(l, b + pad, y); y += titleSize * 1.25; }
    if (head.length) y += size * 1.4;
    ctx.font = `${size}px Georgia, "Times New Roman", serif`;
    ctx.fillStyle = '#e6ddcd';
    for (const lines of body) {
      for (const l of lines) { ctx.fillText(l, b + pad, y); y += lead; }
      y += size * 0.8;
    }
    break;
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

export function createIpad(note) {
  const shape = new THREE.Shape();
  const x0 = -W / 2, y0 = -H / 2;
  shape.moveTo(x0 + R, y0);
  shape.lineTo(x0 + W - R, y0); shape.quadraticCurveTo(x0 + W, y0, x0 + W, y0 + R);
  shape.lineTo(x0 + W, y0 + H - R); shape.quadraticCurveTo(x0 + W, y0 + H, x0 + W - R, y0 + H);
  shape.lineTo(x0 + R, y0 + H); shape.quadraticCurveTo(x0, y0 + H, x0, y0 + H - R);
  shape.lineTo(x0, y0 + R); shape.quadraticCurveTo(x0, y0, x0 + R, y0);
  const bodyGeo = new THREE.ExtrudeGeometry(shape, { depth: T, bevelEnabled: false, curveSegments: 6 });
  bodyGeo.translate(0, 0, -T / 2);
  const body = new THREE.Mesh(bodyGeo, new THREE.MeshStandardMaterial({ color: 0x3b3c40, metalness: 0.85, roughness: 0.38 }));

  // the screen glows on its own, so it is unlit and skips tone mapping (dimmed a touch to sit in the scene)
  const screen = new THREE.Mesh(new THREE.PlaneGeometry(W, H), new THREE.MeshBasicMaterial({
    map: drawScreen(note), transparent: true, toneMapped: false, color: 0xd8d8d8 }));
  screen.position.z = T / 2 + 0.0002;

  const ipad = new THREE.Group();
  ipad.name = 'iPad';
  ipad.add(body, screen);
  ipad.position.set(0, 0.012 + H / 2 + 0.001, 0.014 + T / 2 + 0.0005);   // standing on the ledge, back on the desk

  const desk = new THREE.Group();                    // the desk's own frame, in Blender axes
  desk.rotation.x = DESK_TILT;
  desk.position.copy(DESK_POS);
  desk.add(ipad);
  const root = new THREE.Group();                    // Blender Z-up to glTF Y-up, as the exporter does
  root.rotation.x = -Math.PI / 2;
  root.add(desk);
  return { object: root, hit: ipad };
}
