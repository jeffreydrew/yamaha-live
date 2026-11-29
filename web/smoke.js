// Light wisps: the GLSL port of build_material() in piano_smoke.py.
//
// Each struck key releases ONE wisp that detaches from the key, rises slowly while it curls and fades
// within a few seconds. With t = seconds since the strike and vn = velocity/127 a wisp spans from
// tail(t) to top(t) metres above the key with brightness glow(t): puffGlow / puffTop / puffTail below
// are piano_smoke.puff_glow / puff_top / puff_tail. The piece file only lists the strikes.
// (Blender axes inside this object: Z up, player at -Y.)
//
// Blender draws each wisp on two crossed planes. Here the same two planes are cut down to a strip
// that follows the wisp (rows evenly spaced between tail and top, centred on the curling centre
// line, one wisp radius wide), so almost no transparent pixel is shaded for nothing.
// All wisps of all keys are one instanced draw call; a second one draws the glow on the keys.
import * as THREE from 'three';

const ROWS = 72;           // strip rows per plane
const CREAM = [1.0, 0.90, 0.70];
const GAIN = 0.22;         // emission -> screen: stands in for Blender's view transform
const FREQ = 0.55;         // simplex noise has finer features than Blender's Perlin noise at the same scale
const SATURATION = 1.7;    // as the Hue/Saturation node in the Blender material

const NOISE = /* glsl */`
// 3D simplex noise, Ian McEwan / Stefan Gustavson (MIT), https://github.com/stegu/webgl-noise
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z);
  vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
`;

const WISP_VERT = /* glsl */`
precision highp float;
attribute vec4 aKey;     // foot of the wisp on its key: x, y, z (Blender axes), rotation about Z
attribute vec3 aCol;     // key colour
attribute vec4 aPuff;    // glow, top, tail (m), seed of the slot's current wisp
uniform float uTime;     // Blender's shader clock (s)
uniform float uH0;
uniform vec3 uCam;       // camera position in this object's space
varying vec2 vS;         // offset from the wisp's centre line (m)
varying float vZ;        // height above the key (m)
varying float vFacing;
varying vec4 vPuff;
varying vec3 vCol;
${NOISE}
void main(){
  float glow=aPuff.x, top=aPuff.y, tail=aPuff.z, seed=aPuff.w;
  vPuff=aPuff; vCol=aCol;
  if(glow<=0.004){ gl_Position=vec4(2.0,2.0,2.0,1.0); vS=vec2(0.0); vZ=0.0; vFacing=0.0; return; }
  float z=mix(tail,top,position.z);
  float zn=z/uH0;
  // curl: two slow noises bend the wisp sideways, more the higher it climbs
  vec3 q=vec3(seed,uTime*0.05*${FREQ.toFixed(2)},z*2.2*${FREQ.toFixed(2)});
  vec2 d=vec2(snoise(q)+0.45*snoise(q*2.0+7.3), snoise(q+53.7)+0.45*snoise(q*2.0+91.1))*0.24*(pow(zn,1.4)*0.26);
  float w=position.x*((zn*0.07+0.007)*1.06+0.003);
  bool first=position.y<0.5;
  vec2 loc=first?vec2(d.x+w,0.0):vec2(0.0,d.y+w);
  vS=loc-d; vZ=z;
  float c=cos(aKey.w), s=sin(aKey.w);
  vec3 p=aKey.xyz+vec3(c*loc.x-s*loc.y, s*loc.x+c*loc.y, z);
  // a plane seen edge-on would show as a bright line: fade it out as it turns away from the camera
  vec3 nrm=first?vec3(-s,c,0.0):vec3(c,s,0.0);
  vFacing=smoothstep(0.10,0.45,abs(dot(nrm,normalize(uCam-p))));
  gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.0);
}
`;

const WISP_FRAG = /* glsl */`
precision highp float;
uniform float uTime, uGain, uH0, uPlaneH, uBright;
const float FREQ=${FREQ.toFixed(2)};
uniform vec3 uCream, uEmber1, uEmber2;
varying vec2 vS; varying float vZ; varying float vFacing; varying vec4 vPuff; varying vec3 vCol;
${NOISE}
void main(){
  float glow=vPuff.x, seed=vPuff.w;
  float zn=vZ/uH0, topn=vPuff.y/uH0, tailn=vPuff.z/uH0;
  float width=zn*0.07+0.007;
  float hmask=1.0-smoothstep(0.0,width,length(vS));
  // the wisp's extent: between tail and top, both rising over its life; long soft ends
  float head=1.0-smoothstep(topn-(0.14+0.18*topn),topn,zn);
  float foot=smoothstep(tailn,tailn+0.12+0.25*tailn,zn);
  float base=smoothstep(0.0,0.03,zn)*max(1.0-0.5*zn,0.0);
  float ext=head*foot*glow*vFacing*(1.0-smoothstep(uPlaneH-0.25,uPlaneH,vZ));
  if(hmask*ext<0.002) discard;
  // thin curling filaments: ridges of a distorted noise, drifting up slowly; plus a sheer body
  vec3 cf=vec3(vS*7.0,(vZ-uTime*0.03)*3.5);
  vec3 pf=cf*1.6*FREQ+vec3(seed*1.3+uTime*0.07,seed*0.6,0.0);
  pf.xy+=0.45*vec2(snoise(pf*0.7+17.0),snoise(pf*0.7+41.0));
  float nf=0.5+0.30*(snoise(pf)+0.4*snoise(pf*2.0+5.7));
  float fil=1.0-smoothstep(0.0,0.035+0.05*zn,abs(nf-0.5));
  float body=smoothstep(0.35,0.65,nf)*0.26;
  float dens=clamp(fil+body,0.0,1.0)*hmask*base*ext;
  float alpha=clamp(dens*2.6,0.0,1.0);
  vec3 col=mix(vCol,uCream,clamp(dens*dens,0.0,1.0))*dens*alpha*uBright;
  // a few embers inside the wisp
  float ne=0.5+0.36*snoise(vec3(vS*150.0,(vZ-uTime*0.03)*75.0)+vec3(seed,uTime*0.4,0.0));
  col+=mix(uEmber1,uEmber2,min(zn,1.0))*smoothstep(0.79,0.82,ne)*hmask*ext*12.0;
  col=1.0-exp(-col*uGain);                                   // soft shoulder instead of clipping
  gl_FragColor=vec4(col,1.0);
  #include <colorspace_fragment>
}
`;

const GLOW_VERT = /* glsl */`
attribute vec4 aKey;     // x, y, z, glow energy
attribute vec3 aCol;
varying vec2 vUv; varying vec4 vC;
void main(){
  vUv=position.xy;
  vC=vec4(aCol,aKey.w);
  vec3 p=aKey.xyz+vec3(position.x*0.030,position.y*0.10,0.003);
  gl_Position=aKey.w>0.003?projectionMatrix*modelViewMatrix*vec4(p,1.0):vec4(2.0,2.0,2.0,1.0);
}
`;
const GLOW_FRAG = /* glsl */`
precision highp float;
varying vec2 vUv; varying vec4 vC;
void main(){
  float f=exp(-dot(vUv,vUv)*3.2)*(1.0-smoothstep(0.7,1.0,length(vUv)));
  vec3 col=1.0-exp(-vC.rgb*vC.a*f*0.38);
  gl_FragColor=vec4(col,1.0);
  #include <colorspace_fragment>
}
`;

function keyColour(n, stops) {
  const x = (n - 21) / 87;
  for (let i = 1; i < stops.length; i++) {
    const [a, ca] = stops[i - 1], [b, cb] = stops[i];
    if (x <= b) { const t = (x - a) / (b - a); return ca.map((c, k) => c + (cb[k] - c) * t); }
  }
  return stops[stops.length - 1][1];
}

// piano_smoke.puff_glow / puff_top / puff_tail
function puffGlow(t, vn) {
  const tau = 1.1 + 0.6 * vn, d = Math.max(t - 0.35, 0);
  return (0.65 + 0.6 * Math.pow(vn, 1.2)) * Math.min(Math.max(t / 0.03, 0), 1)
    * (0.85 * Math.exp(-d / tau) + 0.15 * Math.exp(-d / (2.2 * tau)));
}
const puffTop = (t, vn, R) => 0.12 + R * (1 - Math.exp(-t * (0.12 + 0.045 * vn) / R));
const puffTail = (t, R) => 0.9 * R * (1 - Math.exp(-Math.max(t - 0.5, 0) * 0.0825 / (0.9 * R)));

function saturate(c, k) {                            // HSV saturation * k, like Blender's node
  const mx = Math.max(...c), mn = Math.min(...c);
  if (mx <= 0) return c;
  const s = (mx - mn) / mx, s2 = Math.min(s * k, 1);
  return s > 0 ? c.map((x) => mx - (mx - x) * (s2 / s)) : c;
}

// keyX: Map(midi -> x of the key's bone head). Returns { object, update(audioSeconds, camera) }.
export function createSmoke(piece, keyX) {
  const sm = piece.smoke, SLOTS = sm.slots, NF = sm.puffFields.length, R = sm.riseMax;
  const keys = Object.keys(sm.puffs).map(Number).filter((n) => keyX.has(n)).sort((a, b) => a - b);
  const lanes = [];                                  // one per (key, slot): that slot's wisps in time order
  const aKey = [], aCol = [], gKey = [], gCol = [];
  keys.forEach((n, ki) => {
    const black = [1, 3, 6, 8, 10].includes(n % 12);
    const [y, z] = black ? sm.black : sm.white;
    const col = keyColour(n, sm.stops), flat = sm.puffs[n];
    gKey.push(keyX.get(n), y, z, 0); gCol.push(...col);
    for (let s = 0; s < SLOTS; s++) {
      const lane = [];                               // [on_s, vn, seed]
      for (let i = 0; i < flat.length; i += NF) if (flat[i + 2] === s) lane.push([flat[i], flat[i + 1], flat[i + 3]]);
      lanes.push({ lane, i: 0, key: ki });
      aKey.push(keyX.get(n), y, z, 0.6 * s + n * 0.37);               // as build_wisps()
      aCol.push(...saturate(col, SATURATION));
    }
  });

  // strip: x = side (-1 / +1), y = which plane (0 / 1), z = 0..1 from the wisp's tail to its top
  const pos = [], idx = [];
  for (let pl = 0; pl < 2; pl++) {
    const b = pos.length / 3;
    for (let j = 0; j <= ROWS; j++) pos.push(-1, pl, j / ROWS, 1, pl, j / ROWS);
    for (let j = 0; j < ROWS; j++) { const a = b + 2 * j; idx.push(a, a + 1, a + 3, a, a + 3, a + 2); }
  }
  const geo = new THREE.InstancedBufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  geo.setIndex(idx);
  geo.setAttribute('aKey', new THREE.InstancedBufferAttribute(new Float32Array(aKey), 4));
  geo.setAttribute('aCol', new THREE.InstancedBufferAttribute(new Float32Array(aCol), 3));
  const puff = new THREE.InstancedBufferAttribute(new Float32Array(lanes.length * 4), 4);
  puff.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute('aPuff', puff);
  geo.instanceCount = lanes.length;
  const common = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, toneMapped: false };
  const mat = new THREE.ShaderMaterial({
    ...common, vertexShader: WISP_VERT, fragmentShader: WISP_FRAG,
    uniforms: {
      uTime: { value: 0 }, uGain: { value: GAIN }, uCam: { value: new THREE.Vector3() },
      uH0: { value: sm.h0 }, uPlaneH: { value: sm.planeH }, uBright: { value: sm.bright },
      uCream: { value: new THREE.Vector3(...CREAM) },
      uEmber1: { value: new THREE.Vector3(...sm.embers[0]) }, uEmber2: { value: new THREE.Vector3(...sm.embers[1]) },
    },
  });
  const wisps = new THREE.Mesh(geo, mat);
  wisps.frustumCulled = false;
  wisps.renderOrder = 2;

  const ggeo = new THREE.InstancedBufferGeometry();
  ggeo.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 1, -1, 0, 1, 1, 0, -1, 1, 0], 3));
  ggeo.setIndex([0, 1, 2, 0, 2, 3]);
  const glow = new THREE.InstancedBufferAttribute(new Float32Array(gKey), 4);
  glow.setUsage(THREE.DynamicDrawUsage);
  ggeo.setAttribute('aKey', glow);
  ggeo.setAttribute('aCol', new THREE.InstancedBufferAttribute(new Float32Array(gCol), 3));
  ggeo.instanceCount = keys.length;
  const glows = new THREE.Mesh(ggeo, new THREE.ShaderMaterial({ ...common, vertexShader: GLOW_VERT, fragmentShader: GLOW_FRAG }));
  glows.frustumCulled = false;
  glows.renderOrder = 1;

  const object = new THREE.Group();
  object.rotation.x = -Math.PI / 2;                  // Blender (x, y, z) -> three.js (x, z, -y)
  object.add(glows, wisps);

  const cam = new THREE.Vector3();
  function update(t, camera) {
    const P = puff.array, G = glow.array;
    for (let k = 0; k < keys.length; k++) G[4 * k + 3] = 0;
    for (let li = 0; li < lanes.length; li++) {
      const L = lanes[li], lane = L.lane;
      // the slot's current wisp: the last one struck at or before t
      let i = L.i;
      if (i >= lane.length || lane[i][0] > t) i = 0;
      while (i + 1 < lane.length && lane[i + 1][0] <= t) i++;
      L.i = i;
      const p = lane[i];
      let g = 0, top = 0, tail = 0, seed = 0;
      if (p && p[0] <= t) {
        const age = t - p[0], nx = lane[i + 1];
        g = puffGlow(age, p[1]);
        if (nx) g *= Math.min(Math.max((nx[0] - 1 / 24 - t) / sm.fade, 0), 1);   // slot needed again: fade out first
        top = puffTop(age, p[1], R); tail = puffTail(age, R); seed = p[2];
        if (g > G[4 * L.key + 3]) G[4 * L.key + 3] = g;
      }
      P[4 * li] = g; P[4 * li + 1] = top; P[4 * li + 2] = tail; P[4 * li + 3] = seed;
    }
    puff.needsUpdate = true; glow.needsUpdate = true;
    mat.uniforms.uTime.value = t + sm.timeOffset;
    object.updateWorldMatrix(true, false);
    mat.uniforms.uCam.value.copy(object.worldToLocal(cam.copy(camera.position)));
  }
  return { object, update, count: lanes.length };
}
