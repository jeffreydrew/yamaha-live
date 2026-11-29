// Glowing smoke wisps: the GLSL port of build_material() in piano_smoke.py.
//
// Model (Blender axes inside this object: Z up, player at -Y). A parcel of smoke at height z above
// the key has age a = -TAU * ln(1 - z/hm). With `age` = seconds since the strike, that parcel left
// the key `since = age - a` seconds after the strike and exists only while 0 < since < hold.
// Per puff the browser therefore needs only: age, hold, amp, hm (baked in the piece file).
//
// Blender draws each wisp on two crossed 0.8 x 1.5 m planes. Here the same two planes are cut down
// to a ribbon that follows the plume (rows are spaced evenly in parcel age, centred on the curling
// centre line, one plume radius wide), so almost no transparent pixel is shaded for nothing.
// All wisps of all keys are one instanced draw call; a second one draws the glow on the keys.
import * as THREE from 'three';

const ROWS = 128;          // ribbon rows per plane (fine enough to follow the fast wobble of the centre line)
const CREAM = [1.0, 0.90, 0.70];
const BRIGHT = 9.0;        // piano_smoke.BRIGHT
const GAIN = 0.22;         // BRIGHT -> screen: stands in for Blender's view transform
const FREQ = 0.55;         // simplex noise has finer features than Blender's Perlin noise at the same scale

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
attribute vec4 aCol;     // key colour rgb, seed
attribute vec4 aPuff;    // age, hold, amp, hm of the slot's current puff
uniform float uTime;     // Blender's shader clock (s)
uniform float uTau;
uniform vec3 uCam;       // camera position in this object's space
varying vec2 vS;         // offset from the plume's centre line (m)
varying float vA;        // parcel age (s)
varying float vFacing;
varying vec4 vPuff;
varying vec4 vCol;
${NOISE}
void main(){
  float age=aPuff.x, hold=aPuff.y, amp=aPuff.z, hm=aPuff.w, seed=aCol.w;
  float aTop=min(age,8.5);                    // the strike's first smoke is here by now
  float aBot=max(age-hold-0.45,0.0);          // nothing younger exists once the key is up
  vPuff=aPuff; vCol=aCol;
  if(amp<=0.0||aTop<=aBot){ gl_Position=vec4(2.0,2.0,2.0,1.0); vS=vec2(0.0); vA=0.0; vFacing=0.0; return; }
  float a=mix(aBot,aTop,position.z);
  float z=hm*(1.0-exp(-a/uTau));
  float te=uTime-a;                            // when this parcel left the key
  float wdt=0.008+0.028*pow(a,0.85);
  // curl: the centre line snakes sideways, more the older (higher) the smoke is
  vec3 q1=vec3(seed,te*1.1,uTime*0.12), q2=vec3(seed+31.0,te*4.5,uTime*0.3);
  vec2 n1=vec2(snoise(q1)+0.45*snoise(q1*2.0+7.3), snoise(q1+53.7)+0.45*snoise(q1*2.0+91.1))*0.24;
  vec2 n2=vec2(snoise(q2), snoise(q2+53.7))*0.22;
  vec2 d=n1*min(0.075*pow(a,1.1),0.36)+n2*(wdt*1.6);
  float w=position.x*(wdt*1.06+0.003);
  bool first=position.y<0.5;
  vec2 loc=first?vec2(d.x+w,0.0):vec2(0.0,d.y+w);
  vS=loc-d; vA=a;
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
uniform float uTime, uTau, uGain;
const float FREQ=${FREQ.toFixed(2)};
uniform vec3 uCream, uEmber1, uEmber2;
varying vec2 vS; varying float vA; varying float vFacing; varying vec4 vPuff; varying vec4 vCol;
${NOISE}
void main(){
  float age=vPuff.x, hold=vPuff.y, amp=vPuff.z, hm=vPuff.w, seed=vCol.w;
  float a=max(vA,0.0);
  float since=age-a;                                         // emitted this long after the strike
  float head=smoothstep(0.0,0.12,since);
  float foot=1.0-smoothstep(0.0,0.45,since-hold);
  float emit=min(0.55*exp(-since/0.5)+0.45*exp(-since/6.0),1.0);   // burst, then a steady feed
  float diss=exp(-a/3.5)*(1.0-smoothstep(5.0,8.5,a));        // thins out and is gone on its own
  float wdt=0.008+0.028*pow(a,0.85);
  float hmask=1.0-smoothstep(0.0,wdt,length(vS));
  float base=smoothstep(0.0,0.012,hm*(1.0-exp(-a/uTau)))*vFacing;
  float env=hmask*head*foot*base*emit*diss*amp;
  if(env<0.002) discard;
  vec2 uv=vS/wdt;                                            // the pattern spreads as the plume widens
  float te=uTime-a;                                          // ... and travels up with the smoke
  // soft body, eaten away with age so old smoke breaks into shreds
  vec3 pb=vec3(uv*0.45,te*2.4)*FREQ+vec3(seed*1.7+uTime*0.07,seed*0.9,0.0);
  float o1=snoise(pb);
  float nb=0.5+0.30*(o1+0.5*snoise(pb*2.0+19.1));
  float thr=mix(0.22,0.70,clamp((a-0.3)/7.2,0.0,1.0));
  float body=smoothstep(thr,thr+0.2,nb);
  // thin curling filaments: ridges of a distorted noise
  vec3 pf=vec3(uv*0.8,te*5.0)*FREQ+vec3(seed+uTime*0.10,seed*0.6,0.0);
  pf.xy+=0.35*vec2(o1,snoise(pf*0.7+41.0));
  float nf=0.5+0.30*(snoise(pf)+0.4*snoise(pf*2.0+5.7));
  float fil=1.0-smoothstep(0.0,0.11,abs(nf-0.5));
  float dens=body*(0.45+0.7*fil)*env;
  vec3 col=mix(vCol.rgb,uCream,clamp(dens*dens,0.0,1.0))*dens*${BRIGHT.toFixed(1)};
  // a few embers riding in the young smoke
  float ne=0.5+0.36*snoise(vec3(vS*150.0,te*55.0)+vec3(seed,uTime*0.4,0.0));
  float spark=smoothstep(0.79,0.82,ne)*hmask*head*foot*diss*amp*vFacing;
  col+=mix(uEmber1,uEmber2,smoothstep(0.0,4.0,a))*spark*10.0;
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

// keyX: Map(midi -> x of the key's bone head). Returns { object, update(audioSeconds, camera) }.
export function createSmoke(piece, keyX) {
  const sm = piece.smoke, SLOTS = sm.slots, NF = sm.puffFields.length;
  const keys = Object.keys(sm.puffs).map(Number).filter((n) => keyX.has(n)).sort((a, b) => a - b);
  const lanes = [];                                  // one per (key, slot): that slot's puffs in time order
  const aKey = [], aCol = [], gKey = [], gCol = [];
  keys.forEach((n, ki) => {
    const black = [1, 3, 6, 8, 10].includes(n % 12);
    const [y, z] = black ? sm.black : sm.white;
    const col = keyColour(n, sm.stops), flat = sm.puffs[n];
    gKey.push(keyX.get(n), y, z, 0); gCol.push(...col);
    for (let s = 0; s < SLOTS; s++) {
      const lane = [];
      for (let i = 0; i < flat.length; i += NF) if (flat[i + 4] === s) lane.push(flat.slice(i, i + 4));
      lanes.push({ lane, i: 0, key: ki });
      aKey.push(keyX.get(n), y, z, 0.6 * s + n * 0.37);               // as build_wisps()
      aCol.push(...col, (n * 13.7 + s * 41.3) % 97);
    }
  });

  // ribbon: x = side (-1 / +1), y = which plane (0 / 1), z = 0..1 along the visible part of the plume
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
  geo.setAttribute('aCol', new THREE.InstancedBufferAttribute(new Float32Array(aCol), 4));
  const puff = new THREE.InstancedBufferAttribute(new Float32Array(lanes.length * 4), 4);
  puff.setUsage(THREE.DynamicDrawUsage);
  geo.setAttribute('aPuff', puff);
  geo.instanceCount = lanes.length;
  const common = { transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, toneMapped: false };
  const mat = new THREE.ShaderMaterial({
    ...common, vertexShader: WISP_VERT, fragmentShader: WISP_FRAG,
    uniforms: {
      uTime: { value: 0 }, uTau: { value: sm.tauRise }, uGain: { value: GAIN }, uCam: { value: new THREE.Vector3() },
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
      // the slot's current puff: the last one struck at or before t
      let i = L.i;
      if (i >= lane.length || lane[i][0] > t) i = 0;
      while (i + 1 < lane.length && lane[i + 1][0] <= t) i++;
      L.i = i;
      const p = lane[i];
      let age = -1, hold = 0, amp = 0, hm = 1.4;
      if (p && p[0] <= t) {
        age = t - p[0]; hold = p[1]; amp = p[2]; hm = p[3];
        if (age > hold + sm.life) amp = 0;                           // fully dissipated
        const nx = lane[i + 1];
        if (nx && nx[0] - (p[0] + hold) < sm.life) {                 // slot needed again while still alive: quick fade
          const f0 = Math.max(nx[0] - 0.7, p[0] + 0.1);
          if (t > f0) amp *= Math.max(0, (nx[0] - t) / Math.max(nx[0] - f0, 1e-3));
        }
        // glow on the key: bright on the strike, a low ember while held (the Blender point light)
        const g = p[2] * (Math.exp(-age / 0.45) + 0.22 * Math.exp(-age / 5)) * Math.min(age / 0.03, 1)
          * Math.exp(-Math.max(age - hold, 0) / 0.35);
        if (g > G[4 * L.key + 3]) G[4 * L.key + 3] = g;
      }
      P[4 * li] = age; P[4 * li + 1] = hold; P[4 * li + 2] = amp; P[4 * li + 3] = hm;
    }
    puff.needsUpdate = true; glow.needsUpdate = true;
    mat.uniforms.uTime.value = t + sm.timeOffset;
    object.updateWorldMatrix(true, false);
    mat.uniforms.uCam.value.copy(object.worldToLocal(cam.copy(camera.position)));
  }
  return { object, update, count: lanes.length };
}
