/* WebGL2 豪华渲染器：程序化硬表面 3D 坦克/墙体 + HDR 泛光 + GPU 粒子（零外部资产、零 DOM 劫持） */
window.Forge = (() => {
  'use strict';
  const el = id => document.getElementById(id);
  const $q = s => document.querySelector(s);
  const TAU = Math.PI * 2;
  const STORAGE_KEY = 'tankbattle.display.v3';

  const defaults = {
    deluxe: true, quality: 2, shadow: 2, texture: 2, fx: 2, light: 2, model: 2,
    res: 1.0, auto: true, theme: 0, cap: 60, fps: false, motion: true, shake: true,
  };
  let opt = { ...defaults };
  let gl = null, canvas = null, stage = null;
  let boot = false, lost = false, menu = false, failed = '', adapter = '';
  const cache = new Map();
  let noise = null, mapTex = null, spriteBuf = null, beamBuf = null, spriteVao = null, beamVao = null;
  let spriteScratch = new Float32Array(256 * 84), beamScratch = new Float32Array(128 * 84), instScratch = new Float32Array(64 * 12);
  let game = null, heroAngle = 0, heroKit = 0, menuPaint = 0, lastMenu = '';
  let progs = null, targets = null, timer = null, gpuQuery = null, gpuBusy = false, lastGpuMs = 0;
  let refreshHz = 60, tuned = false, field = null, in3D = false, envTime = 0, camCur = [0, 0, 1, 1];
  let perf = { gpuMs: 0, cpuMs: 0, draws: 0, inst: 0, tris: 0, res: [0, 0], cap: 60, refresh: 60, gpu: '' };

  const names = ['铁卫', '双星', '苍鹰', '游骑', '夜行', '堡垒', '白鲸', '指挥', '蜂群', '蛛网', '雷鸣', '回声'];
  const roles = ['重装前锋', '双联火炮', '远程狙击', '机动突击', '高速侦察', '装甲支援', '医疗支援', '战术支援', '近距速射', '减速控制', '重炮爆发', '弹射专精'];
  const presets = ['低', '中', '高', '超高'];
  const PAL = {
    '铁卫': [.32, .43, .47], '双星': [.76, .48, .18], '苍鹰': [.28, .52, .36], '游骑': [.34, .56, .64],
    '夜行': [.24, .30, .44], '堡垒': [.50, .44, .32], '白鲸': [.70, .78, .82], '指挥': [.36, .43, .64],
    '蜂群': [.52, .62, .24], '蛛网': [.46, .32, .62], '雷鸣': [.68, .26, .16], '回声': [.18, .48, .58],
  };
  const TEAM = [[1.0, .58, .16], [.18, .66, 1.0]];
  const KIT_IDX = {};
  names.forEach((n, i) => { KIT_IDX[n] = i; });
  const SKILL_COL = {
    '冲刺': '#8fffd8', '抢修': '#7dffb0', '加速装填': '#ffd166', '侦测': '#63e6ff', '牵引网': '#b59cff',
    '穿甲': '#8ee4ff', '屏障': '#7fe3ff', '维修波': '#7dffb0', '猎杀': '#ff5c6c', '弹幕': '#ffb347',
    '钢铁长城': '#ffd166', '战地医院': '#6cffc0', '脉冲场': '#b18cff', '全域扫描': '#5ff5e0',
    '震荡炮': '#ff8a5c', '超频': '#ffe066', '总攻': '#ffcf5c', '赏金增援': '#ffd166',
  };
  const PU_COL = {
    speed: '#63e6ff', fire: '#ffb347', damage: '#ff6b6b', heal: '#7dffb0',
    shield: '#7fe3ff', bounce: '#b18cff', spread: '#7ef0c6', freeze: '#9fe3ff',
    invincible: '#ffe066', magnet: '#ff9f6e',
  };
  const MAXL = 8;

  const white = [.86, .88, .84], dark = [.095, .133, .155], black = [.045, .066, .078];
  const metal = [.33, .395, .42], edge = [.54, .58, .56], paint = [1, .91, .77], band = [.98, .46, .09], glass = [.21, .89, 1.12];

  const rgb = s => {
    const v = parseInt((s || '#e27538').replace('#', ''), 16);
    return [(v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255];
  };
  const hexRgb = (h, k) => {
    const v = rgb(h);
    return k == null ? v : [v[0] * k, v[1] * k, v[2] * k];
  };
  const mixc = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const rnd = (x, y, s) => {
    const n = Math.sin(x * 127.13 + y * 311.71 + (s || 0) * 74.7) * 43758.5453;
    return n - Math.floor(n);
  };

  /* ---------- 程序化 3D 网格 ---------- */
  function build(kind, name, lod) {
    const data = [], hi = lod > 1, fine = lod > 2, n = fine ? 24 : hi ? 12 : 8;
    function tri(a, b, c, col, m = 0) {
      const [x, y, z] = b.map((v, i) => v - a[i]);
      const [u, v, w] = c.map((t, i) => t - a[i]);
      const nx = y * w - z * v, ny = z * u - x * w, nz = x * v - y * u;
      const L = Math.hypot(nx, ny, nz);
      if (L < .00001) return;
      for (const p of [a, b, c]) data.push(...p, nx / L, ny / L, nz / L, ...col, m);
    }
    function join(a, b, col, m) {
      for (let i = 0; i < a.length; i++) {
        const j = (i + 1) % a.length;
        tri(a[i], a[j], b[j], col, m);
        tri(a[i], b[j], b[i], col, m);
        if (i > 0 && j) { tri(b[0], b[i], b[j], col, m); tri(a[0], a[j], a[i], col, m); }
      }
    }
    function ring(x, y, z, l, w, r) {
      l /= 2; w /= 2; r = Math.min(l, w, r);
      return [[-l + r, -w], [l - r, -w], [l, -w + r], [l, w - r], [l - r, w], [-l + r, w], [-l, w - r], [-l, -w + r]].map(([a, b]) => [x + a, y + b, z]);
    }
    function box(x, y, z, l, w, h, c, m = 0, r = 0, s = 1, off = 0) {
      join(ring(x, y, z - h / 2, l, w, r), ring(x + off, y, z + h / 2, l * s, w * s, r * s), c, m);
    }
    function tube(x, y, z, len, r, c, m = 0, axis = 0, r2 = r, steps = n) {
      function disk(t, R) {
        return Array.from({ length: steps }, (_, i) => {
          const a = i * TAU / steps, b = R * Math.cos(a), d = R * Math.sin(a);
          return axis === 0 ? [x + t, y + b, z + d] : axis === 1 ? [x + d, y + t, z + b] : [x + b, y + d, z + t];
        });
      }
      join(disk(-len / 2, r), disk(len / 2, r2), c, m);
    }
    const heavy = ['铁卫', '堡垒', '雷鸣'].includes(name);
    const scout = ['夜行', '游骑', '蜂群'].includes(name);
    const long = name === '苍鹰', dual = name === '双星', med = name === '白鲸', rocket = name === '蛛网' || name === '回声';

    if (kind === 'brick' || kind === 'steel') {
      const steel = kind === 'steel';
      box(0, 0, 3, 31.95, 31.95, 6, dark, 0, .45);
      box(0, 0, 6.6, 31.8, 31.8, 2.5, white, steel ? 5 : 4, steel ? 2 : .6, .94);
      if (steel && hi) for (const a of [-1, 1]) for (const b of [-1, 1]) tube(11 * a, 11 * b, 8, .6, 1.25, edge, 0, 2, .92, 6);
    } else if (kind === 'hull') {
      const len = scout ? 23 : 27;
      box(0, 0, 3, len - 1, 16, 4, dark, 0, 2);
      for (const side of [-1, 1]) {
        const y = side * 9.1;
        box(0, y, 3.1, len, 5.25, 5.7, black, 0, 1);
        if (hi) {
          for (let j = -3; j <= 3; j++) {
            const x = j * (len - 4) / 6, z = Math.abs(j) === 3 ? 3.5 : 2.6;
            tube(x, y, z, 5.5, 2.28, black, 0, 1);
            tube(x, y, z, 5.68, 1.68, metal, 0, 1);
            tube(x, y, z, 5.82, 1.22, dark, 0, 1);
            if (fine) tube(x, y, z, 6, .7, edge, 0, 1, .66, 8);
          }
          for (const j of [-1, 1]) {
            box(j * len / 2, y, 3.05, .42, 5.32, 5.95, black);
            for (let k = 0; k < 5; k++) box(j * (len / 2 + .18), y, .6 + k * 1.2, .56, 5.4, .67, metal);
          }
          if (fine) for (let j = -10; j <= 10; j++) box(j * 1.2, y, 5.96, 1, 5.5, .3, metal);
        }
        box(0, y, 6.4, len, 5.6, .85, metal, 0, .5);
        const panels = hi ? 5 : lod === 1 ? 3 : 1;
        for (let j = 0; j < panels; j++) {
          const x = (j + .5 - panels / 2) * (len - 1) / panels;
          box(x, y, 7, (len - 1) / panels - .22, 4.95, 1.35, paint, 1, .4, .91);
          if (hi) {
            box(x, side * 11.85, 5.95, (len - 1) / panels - .17, .61, 2.6, dark, 0, .15);
            box(x, side * 12.2, 6.15, (len - 1) / panels - .6, .43, 2.05, j === 3 ? band : paint, j === 3 ? 0 : 1, .15);
          }
        }
        box(10.5, y, 7.86, 1.3, 4.3, .22, white);
        box(12.82, side * 7.75, 6.65, 2.45, 2.7, 1.5, dark);
        box(14.1, side * 7.75, 6.7, .24, 1.85, .73, [1, .84, .49], 2);
        box(-len / 2, side * 9, 5.4, .4, 2.7, .66, [1, .16, .03], 2);
      }
      box(.1, 0, 6.42, len + 1, 16.5, 4.3, paint, 1, 2.4, .84, -.55);
      box(9, 0, 8.58, 5.7, 13, .55, paint, 1, 1, .88);
      box(10, 0, 8.92, 1.2, 11, .18, white);
      for (const j of [-1, 1]) {
        box(-9.8, 3.45 * j, 8.65, 5, 5.5, .46, black, 0, .3);
        if (hi) for (let i = 0; i < 7; i++) box(-11.9 + i * .7, 3.45 * j, 8.97, .35, 5, .27, metal);
        box(5, 7.45 * j, 8.15, 2.9, 1.5, .85, dark);
        box(5, 7.45 * j, 8.64, 1.85, .64, .18, glass, 2);
      }
      tube(0, 0, 8.65, 1, 7, dark, 0, 2);
    } else if (kind === 'gun') {
      const r = heavy ? 8.15 : scout ? 6.2 : 7.25, z = 11.65;
      box(-.7, 0, z, 2 * r, 1.91 * r, 5.6, paint, 1, 3, .78, -.9);
      box(-r - .7, 0, 11.5, 3.5, r * 1.5, 3.7, metal, 0, .65, .92);
      for (const j of [-1, 1]) {
        box(.65, j * (r - .7), 11.5, r * 1.18, 2.25, 4.35, paint, 1, .73, .76);
        box(.72, j * (r - .7), 13.72, 2.18, 1.88, .22, med ? white : band);
        if (hi) {
          box(-5, j * (r - .6), 11.8, 3.1, 1.7, 3.1, dark, 0, .22);
          for (let i = 0; i < 3; i++) tube(2 + i * 1.12, j * (r + .57), 11.6, 1.4, .48, dark, 0, 1);
          box(1.35, j * (r + .48), 11.98, 1.3, .2, 2.94, white);
        }
      }
      tube(-2.6, -2, 14.7, .88, 2.58, dark, 0, 2);
      tube(-2.6, -2, 15.24, .55, 2.26, metal, 0, 2);
      box(-2.6, -2, 15.58, 2.5, .48, .4, dark);
      box(-.8, 2.95, 15, 3, 2, 1.55, dark, 0, .3);
      box(.78, 2.95, 15.3, .28, 1.62, .66, glass, 2);
      if (med) { box(3, 0, 14.7, 4.4, 1.38, .3, white); box(3, 0, 14.7, 1.38, 4.4, .31, white); }
      if (hi) {
        tube(-6, 3.8, 17.9, 8.4, .088, metal, 0, 2, .045, 6);
        tube(-6, 3.8, 14.1, 1.6, .42, dark, 0, 2);
        for (const j of [-1, 1]) box(2, j * 4.5, 14.4, 3, 1.2, .45, metal, 0, .3);
      }
      if (name === '指挥') tube(-4, 2, 16, 1.8, 2.3, edge, 0, 2);
      if (rocket) for (const j of [-1, 1]) box(0, j * 7, 13, 9, 3.3, 3, metal, 0, .5);
      for (const y of dual ? [-2, 2] : [0]) {
        const length = long ? 22 : scout ? 12 : 16, R = heavy ? 1.35 : dual ? .86 : 1.04;
        box(6, y, z, 5, 3 * R, 3.2 * R, dark, 0, .73, .88);
        tube(8 + length / 2, y, z, length, R, metal, 0, 0, R * .73);
        tube(9.6, y, z, 4.7, R * 1.36, paint, 1);
        for (const i of [11.9, 13.1, 6 + length]) tube(i, y, z, .66, R * 1.15, dark);
        tube(7 + length, y, z, .8, R, band);
        tube(8 + length, y, z, 2.2, R * 1.2, edge);
        tube(9.13 + length, y, z, .12, R * .94, black);
      }
    }
    return new Float32Array(data);
  }

  /* ---------- Shaders ---------- */
  const COMMON = `#version 300 es
precision highp float;
uniform vec4 camera;
uniform vec4 quality;
uniform vec4 env;
uniform vec3 flash[${MAXL}];
uniform sampler2D grain;
float noise(vec2 p){ return texture(grain, p/256.).r; }
float fbm(vec2 p){ return noise(p)*.55 + noise(p*2.03+7.1)*.28 + noise(p*4.11+3.7)*.17; }
vec3 lights(vec2 pos){
  vec3 l=vec3(0.);
  for(int i=0;i<${MAXL};i++){
    if(i>=int(quality.y)*2+2) break;
    vec2 d=flash[i].xy-pos;
    l+=vec3(1.,.54,.18)*flash[i].z/(1.+dot(d,d)*.0012);
  }
  return l;
}`;

  const SCENE_VS = COMMON + `
layout(location=0) in vec3 point;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 surface;
layout(location=3) in vec4 pose;
layout(location=4) in vec4 tint;
layout(location=5) in vec4 extra;
out vec3 N,P,local;
out vec4 albedo,mat,extraV;
uniform float shadow;
void main(){
  float c=cos(pose.z), s=sin(pose.z);
  mat2 rot=mat2(c,s,-s,c);
  vec3 a=point*pose.w;
  a.xy=rot*a.xy+pose.xy;
  P=a; local=point;
  N=vec3(rot*normal.xy, normal.z);
  albedo=surface; mat=tint; extraV=extra;
  float hero=env.y;
  float elevation=hero>.5?.86:.36;
  if(shadow>0.){ a.xy+=a.z*vec2(.52,.68)*shadow; a.z=0.; }
  float h=hero>.5?.51:1.;
  vec2 p=vec2(a.x, a.y*h-a.z*elevation);
  float depth=hero>.5?(a.y*.86+a.z*.51):(a.z+a.y*.002);
  gl_Position=vec4((p-camera.xy)*camera.zw, -depth/(hero>.5?130.:120.), 1.);
}`;

  const SCENE_FS = COMMON + `
in vec3 N,P,local;
in vec4 albedo,mat,extraV;
uniform float shadow;
out vec4 color;
void main(){
  if(shadow>0.){ color=vec4(.010,.022,.036,.28); return; }
  float hero=env.y;
  vec3 n=normalize(N);
  float team=mat.a;
  vec3 accent=team>.5?vec3(.20,.68,1.15):vec3(1.18,.62,.16);
  vec3 base=mat.rgb;
  float kind=albedo.a;
  vec3 c=albedo.rgb;
  float grainV=.5;
  if(quality.x>0.){
    vec2 uv=local.xy + local.z*vec2(.37,.91);
    grainV=fbm(uv*(hero>.5?1.1:.72));
    if(kind==1.){
      float camo=smoothstep(.42,.62, fbm(uv*.55+extraV.x*.73));
      vec3 c2=base*.42 + accent*.08;
      c=mix(base*.92, c2, camo*.74);
      c*=.80+.34*fbm(uv*1.7+3.1);
      float seam=smoothstep(.42,.5,abs(fract(local.x*.11+local.y*.03)-.5));
      c*=.88+.12*seam;
      float dirt=1.-smoothstep(1.,11.,local.z);
      c=mix(c, vec3(.22,.20,.17), dirt*.26*(.6+.4*grainV));
      float stripe=smoothstep(.92,.985,abs(fract(local.x*.062+local.y*.012)-.5));
      c=mix(c, accent*1.12, stripe*.72);
      c+=accent*.10*smoothstep(6.,11.,local.z);
    } else if(kind==0.){
      c*=.86+.28*fbm(uv*1.9);
    } else if(kind==2.){
      c=accent*(1.8+.8*grainV);
    } else if(kind==4.){
      vec2 q=local.xy+vec2(16.);
      q.x+=mod(floor(q.y/8.),2.)*8.;
      vec2 k=mod(q,vec2(16.,8.));
      vec2 ed=min(k,vec2(16.,8.)-k);
      float e=min(ed.x,ed.y);
      float bnoise=fbm(floor(q/vec2(16.,8.))+floor(P.xy/32.)*9.);
      c=mix(vec3(.18,.13,.10), vec3(.72,.38,.22)*(.66+.50*bnoise), smoothstep(.18,.85,e));
      c*=.76+.42*grainV;
      c*=.85+.15*(1.-smoothstep(2.,7.,local.z));
    } else if(kind==5.){
      vec2 q=abs(local.xy); float d=max(q.x,q.y);
      c=vec3(.38,.49,.56)*(.84+.30*grainV);
      if(d>12.9) c*=.70;
      if(abs(d-12.9)<.42) c*=.38;
      if(min(abs(q.x-q.y),d)<.6&&d<8.) c*=.54;
      if(q.x>9.&&q.y<4.&&local.x>0.&&mod(floor(P.x/32.)+floor(P.y/32.),3.)<1.)
        c=vec3(.82,.56,.22)*(.5+.5*step(2.,mod(local.x-local.y,4.)));
      c*=.85+.15*(1.-smoothstep(2.,7.,local.z));
    }
  }
  vec3 L=normalize(vec3(-.62,-.78,.92));
  float lit=max(0.,dot(n,L));
  float sky=.5+.5*n.z;
  vec3 V=normalize(mix(vec3(0.,.2,1.),vec3(0.,.86,.51),hero));
  float rim=pow(1.-max(0.,dot(V,n)),3.0);
  vec3 sun=vec3(1.14,1.03,.89);
  vec3 col=c*(vec3(.16,.25,.36)*(.58+.52*sky) + sun*lit*1.04 + vec3(.18,.20,.22)*max(0.,n.y));
  if(quality.y>0.){
    vec3 H=normalize(L+V);
    float sp=pow(max(0.,dot(n,H)), kind==5.?48.:28.);
    col+=sp*(kind==5.?vec3(.78,.88,.98)*.60:vec3(.95,.9,.82)*.22);
    col+=rim*vec3(.20,.36,.52)*(.48+hero*.72);
    col+=vec3(.92,.44,.10)*max(0.,dot(n,normalize(vec3(1.,-.66,.24))))*.22;
    col+=lights(P.xy)*(.18+c);
  }
  if(extraV.y>0.){ col=mix(col, vec3(1.5,1.25,.9), clamp(extraV.y,0.,1.)*.74); }
  if(extraV.z>0.){ col+=accent*extraV.z*.45; }
  if(extraV.w>0.){ col+=vec3(.26,.66,1.0)*.34*extraV.w; }
  if(kind==2.){ col=accent*(2.2+1.3*grainV); }
  if(hero>.5){
    float contact=length(P.xy-vec2(1.5,2.));
    if(P.z<9.1) col*=.48+.52*smoothstep(7.,11.,contact);
    col+=vec3(.22,.48,.64)*pow(max(0.,dot(n,normalize(vec3(-.6,-.7,.3)))),7.);
  }
  col*=mix(1.,.78+.24*smoothstep(0.,8.,P.z),hero);
  if(any(isnan(col))||any(isinf(col))) col=vec3(.02);
  color=vec4(clamp(col,0.,10.),1.);
}`;

  const PLANE_VS = `#version 300 es
out vec2 v;
void main(){ v=vec2((gl_VertexID<<1)&2, gl_VertexID&2)*2.-1.; gl_Position=vec4(v,.999,1.); }`;

  const PLANE_FS = COMMON + `
in vec2 v;
out vec4 color;
uniform highp sampler2D mapTex;
uniform vec2 dims;
float cell(vec2 p){
  if(any(lessThan(p,vec2(0.)))||any(greaterThanEqual(p,dims))) return 0.;
  return floor(texture(mapTex,(floor(p)+.5)/dims).r*255.+.5);
}
float wall(vec2 p){ float a=cell(p); return float(a==1.||a==2.); }
void main(){
  vec2 p=camera.xy+v/camera.zw;
  float t=env.x;
  vec2 q=p;
  if(env.y>.5) q.y/=.51;
  float d=length(q);
  float a=fbm(q*.23), b=fbm(q*.05+7.2);
  float f=quality.x>0.?fbm(q*(env.y>.5?1.6:1.28)):.5;
  float flecks=quality.x>1.?noise(q*.71):.5;
  vec3 c;
  if(env.y>.5){
    float angle=atan(q.y,q.x);
    float fog=(.5+.5*b)*(.65+.35*a);
    c=vec3(.024,.048,.076)+vec3(.05,.13,.20)*fog;
    float haze=exp(-abs(v.y-.32)*2.9);
    c+=vec3(.11,.25,.32)*haze*(.4+.6*noise(q*.03+t*.022));
    c+=vec3(.62,.28,.08)*smoothstep(.35,1.,v.x)*haze;
    c*=.66+.34*f;
    if(d<25.){
      c=vec3(.13,.185,.225)*(.60+.22*f+.34*a+.12*flecks);
      if(d>20.) c*=.68;
      if(fract(angle*7.64)<.018&&d>18.) c*=.22;
      if(abs(d-19.)<.065||abs(d-23.8)<.14) c=vec3(.42,.52,.55);
      if(abs(d-22.)<.22&&sin(angle*9.)>-.6) c=vec3(1.25,.68,.18);
      if(d>22.8&&d<23.45&&fract(angle*36.)<.22) c+=.34;
      c*=.48+.52*smoothstep(9.,20.,length(q*vec2(.82,1.)));
      c+=vec3(.10,.20,.26)*exp(-abs(q.x+8.)*.35)*smoothstep(9.,23.,q.y);
    } else if(v.y<.05){
      c*=.68;
      if(mod(q.x+1.,14.)<.12||mod(q.y,12.)<.15) c*=.55;
      c+=vec3(.15,.42,.50)*exp(-abs(q.x+17.)*.8)*f;
    }
    c*=1.-.36*dot(v,v);
  } else {
    vec2 uv=p/32.;
    if(any(lessThan(uv,vec2(0.)))||any(greaterThanEqual(uv,dims))){ color=vec4(.014,.022,.034,1.); return; }
    float type=cell(uv);
    vec2 k=fract(uv)*32.;
    float joint=min(min(k.x,k.y),min(32.-k.x,32.-k.y));
    vec3 soil=env.z==1.?vec3(.42,.31,.20):env.z==2.?vec3(.145,.23,.34):vec3(.20,.25,.26);
    c=soil*(.54+.36*a+.28*b+.20*f+.10*flecks);
    c*=.88+.12*smoothstep(0.,.72,joint);
    c*=.93+.12*noise(floor(uv));
    if(quality.x>=1.){
      float width=abs(uv.x-.5*dims.x), span=abs(uv.y-.5*dims.y);
      float wear=.34+.42*a+.22*f;
      float road=min(width,span);
      if(road<1.55) c=mix(c, c.bgr*.68, .42);
      if(abs(road-1.46)<.04||(road<.036&&mod(p.x+p.y,35.)<18.)) c=mix(c, vec3(.72,.58,.36), wear*.46);
      float moss=noise(p*.018+36.)+.26*flecks;
      if(moss>.82) c=mix(c, vec3(.16,.24,.12), .36);
    }
    if(abs(k.x-16.)<.5&&abs(k.y-16.)<2.||abs(k.y-16.)<.5&&abs(k.x-16.)<2.) c+=.045;
    if(type==3.){
      float w=noise(p*vec2(.12,.43)+vec2(t*.7,t*1.2));
      c=mix(vec3(.025,.15,.25),vec3(.08,.48,.60),w*.52+b*.48);
      c+=vec3(.48,.82,.90)*smoothstep(.74,.99,w);
      if(joint<2.4&&cell((p+sign(k-16.)*2.4)/32.)!=3.) c+=.22;
      if(quality.y>0.) c+=vec3(.88,.72,.38)*smoothstep(.86,.99,noise(p*1.7+vec2(t*.4,-t*.7)))*.55;
    }
    if(type==4.){
      vec2 wind=p+vec2(sin(p.y*.14+t*1.6)*1.2,0.);
      float grass=fbm(wind*vec2(.77,.23));
      c=mix(vec3(.05,.17,.11),vec3(.42,.68,.18),grass*grass+f*.18);
      c*=.65+.35*smoothstep(0.,3.,joint);
      c+=vec3(.16,.24,.06)*smoothstep(.62,.9,noise(p*.9+3.))*.48;
    }
    if(env.w>0.){
      float s=wall(uv-vec2(.15,.21));
      if(env.w>1.) s=(s+wall(uv-vec2(.06,.10))+wall(uv-vec2(.12,.15)))/3.;
      if(env.w>2.) s=.76*s+.24*wall(uv-vec2(.20,.25));
      c*=1.-s*.48;
    }
    if(quality.y>0.) c+=lights(p);
    if(quality.y>=2.){
      float drift=noise(p*.005+vec2(t*.016,t*.008));
      c*=.84+.30*drift;
      c+=vec3(.04,.065,.085)*(1.-drift)*smoothstep(.56,.87,b);
    }
    c*=1.-.14*dot(v,v);
  }
  if(any(isnan(c))||any(isinf(c))) c=vec3(.02);
  color=vec4(clamp(c,0.,10.),1.);
}`;

  const SPRITE_VS = `#version 300 es
precision highp float;
uniform vec4 camera;
layout(location=0) in vec4 iData;
layout(location=1) in vec4 iCol;
layout(location=2) in vec4 iExtra;
layout(location=3) in vec2 corner;
out vec2 uv; out vec4 col; out float shape;
void main(){
  float c=cos(iData.w), s=sin(iData.w);
  vec2 cr=vec2(corner.x*(iExtra.y>0.?iExtra.y:1.), corner.y);
  vec2 p=iData.xy+vec2(cr.x*c-cr.y*s, cr.x*s+cr.y*c)*iData.z;
  gl_Position=vec4((p-camera.xy)*camera.zw,0.,1.);
  uv=corner; col=iCol; shape=iExtra.x;
}`;
  const SPRITE_FS = `#version 300 es
precision highp float;
in vec2 uv; in vec4 col; in float shape;
out vec4 color;
void main(){
  float d=length(uv), a=0.;
  if(shape<.5){ a=exp(-d*d*3.2); }
  else if(shape<1.5){ a=1.-smoothstep(.15,1.,d); a*=a; }
  else if(shape<2.5){ a=(1.-smoothstep(.1,1.,d))*.75; }
  else if(shape<3.5){ float r=abs(d-.76); a=(1.-smoothstep(.02,.19,r))*(1.-smoothstep(.82,1.,d)); }
  else { a=pow(max(0.,1.-d),3.5); }
  a*=1.-smoothstep(.92,1.05,d);
  float al=col.a*a;
  color=vec4(col.rgb*al, al);
}`;

  const BEAM_VS = `#version 300 es
precision highp float;
uniform vec4 camera;
layout(location=0) in vec4 aEnds;
layout(location=1) in vec4 iCol;
layout(location=2) in vec4 iMisc;
layout(location=3) in vec2 uvs;
out vec2 uv; out vec4 col; out vec4 misc;
void main(){
  vec2 a=aEnds.xy, b=aEnds.zw, d=b-a;
  float L=max(.001,length(d)); vec2 dir=d/L, nrm=vec2(-dir.y,dir.x);
  vec2 p=mix(a,b,uvs.x)+nrm*uvs.y*iMisc.x;
  gl_Position=vec4((p-camera.xy)*camera.zw,0.,1.);
  uv=uvs; col=iCol; misc=iMisc; misc.x=L;
}`;
  const BEAM_FS = `#version 300 es
precision highp float;
in vec2 uv; in vec4 col; in vec4 misc;
uniform float time;
out vec4 color;
void main(){
  float w=abs(uv.y);
  float core=exp(-w*w*8.) + .40*exp(-w*w*2.2);
  float pulse=.76+.24*sin(uv.x*22.-misc.w*9.+misc.z*4.7);
  float taper=smoothstep(0.,.06,uv.x)*(1.-smoothstep(.94,1.,uv.x));
  if(misc.y>1.5){
    float jag=sin(uv.x*44.+misc.z*7.3)*.26*sin(uv.x*3.14159);
    core*=1.-smoothstep(.55,.95,abs(uv.y-jag));
  }
  if(misc.y>.5&&misc.y<1.5) pulse=.85+.15*sin(uv.x*40.-misc.w*20.);
  color=vec4(col.rgb*(core*1.15), col.a*core*pulse*taper);
}`;

  const FULL_VS = `#version 300 es
out vec2 v; void main(){ vec2 p=vec2((gl_VertexID<<1)&2, gl_VertexID&2)*2.-1.; v=p*.5+.5; gl_Position=vec4(p,0.,1.); }`;
  const BRIGHT_FS = `#version 300 es
precision highp float;
in vec2 v; out vec4 color; uniform sampler2D tex; uniform vec2 texel;
void main(){
  vec3 c=vec3(0.);
  for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++) c+=texture(tex, v+vec2(x,y)*texel*.5).rgb;
  c/=9.;
  float l=dot(c,vec3(.2126,.7152,.0722));
  float k=max(0.,l-.72)/max(.001,l);
  color=vec4(c*k*1.35,1.);
}`;
  const BLUR_FS = `#version 300 es
precision highp float;
in vec2 v; out vec4 color; uniform sampler2D tex; uniform vec2 dir;
void main(){
  vec3 c=texture(tex,v).rgb*.2270;
  c+=(texture(tex,v+dir*1.3846).rgb+texture(tex,v-dir*1.3846).rgb)*.3162;
  c+=(texture(tex,v+dir*3.2308).rgb+texture(tex,v-dir*3.2308).rgb)*.0703;
  color=vec4(c,1.);
}`;
  const COMP_FS = `#version 300 es
precision highp float;
in vec2 v; out vec4 color;
uniform sampler2D scene, bloom;
uniform vec2 texel; uniform vec4 params; uniform vec4 cc;
vec3 aces(vec3 x){ x*=.62; return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.); }
void main(){
  vec2 p=v, rad=p-vec2(.5);
  float ca=cc.z*length(rad);
  vec3 col=vec3(texture(scene,p+rad*ca).r, texture(scene,p).g, texture(scene,p-rad*ca).b);
  col+=texture(bloom,p).rgb*params.y;
  col*=params.x;
  col=aces(col);
  float l=dot(col,vec3(.2126,.7152,.0722));
  col=mix(vec3(l),col,cc.x);
  col=clamp((col-.5)*cc.y+.5,0.,1.);
  col*=1.-params.w*smoothstep(.30,.94,length(rad)*1.3);
  float g=fract(sin(dot(p*vec2(1234.5,7654.3)+cc.w*17.1,vec2(12.9898,78.233)))*43758.5453);
  col+=(g-.5)*params.z;
  color=vec4(col,1.);
}`;
  const FXAA_FS = `#version 300 es
precision highp float;
in vec2 v; out vec4 color; uniform sampler2D tex; uniform vec2 texel;
void main(){
  vec3 m=texture(tex,v).rgb;
  vec3 l=texture(tex,v+vec2(-1.,0.)*texel).rgb, r=texture(tex,v+vec2(1.,0.)*texel).rgb;
  vec3 u=texture(tex,v+vec2(0.,-1.)*texel).rgb, d=texture(tex,v+vec2(0.,1.)*texel).rgb;
  float edge=abs(dot(vec3(.299,.587,.114),l-r))+abs(dot(vec3(.299,.587,.114),u-d));
  if(edge<.08){ color=vec4(m,1.); return; }
  color=vec4(mix(m,(l+r+u+d)*.25,mix(.12,.45,smoothstep(.08,.35,edge))),1.);
}`;

  /* ---------- GL 工具 ---------- */
  function timerStart() { if (!timer || gpuBusy) return; try { gpuQuery = gl.createQuery(); gl.beginQuery(timer.TIME_ELAPSED_EXT, gpuQuery); gpuBusy = true; } catch { gpuQuery = null; gpuBusy = false; } }
  function timerEnd() { if (!gpuBusy || !gpuQuery) return; try { gl.endQuery(timer.TIME_ELAPSED_EXT); } catch {} }
  function timerPoll() {
    if (!gpuQuery || !timer) return;
    try {
      if (gl.getQueryParameter(gpuQuery, gl.QUERY_RESULT_AVAILABLE)) {
        const ns = gl.getQueryParameter(gpuQuery, gl.QUERY_RESULT);
        if (isFinite(ns) && ns > 0) lastGpuMs = +(ns / 1e6).toFixed(2);
        gl.deleteQuery(gpuQuery); gpuQuery = null; gpuBusy = false;
      }
    } catch { gpuQuery = null; gpuBusy = false; }
  }
  function targetFps() { const c = opt.cap || 0; if (!c) return 0; return refreshHz > 0 ? Math.min(c, refreshHz) : c; }
  function measureRefresh() {
    const vals = []; let last = 0;
    const f = ts => {
      if (last) vals.push(ts - last);
      last = ts;
      if (vals.length < 36) { requestAnimationFrame(f); return; }
      vals.sort((a, b) => a - b);
      const med = vals[Math.floor(vals.length / 2)] || 16.67;
      let hz = Math.round(1000 / Math.max(4, med));
      for (const std of [60, 75, 90, 120, 144, 165, 240]) if (Math.abs(hz - std) <= 4) { hz = std; break; }
      refreshHz = Math.max(30, Math.min(360, hz));
    };
    requestAnimationFrame(f);
  }
  function autoTune() {
    if (tuned) return;
    tuned = true;
    try { if (localStorage.getItem(STORAGE_KEY)) return; } catch {}
    const g = String(adapter || '');
    if (/RTX\s*(40|50)|RX\s*7[0-9]|RX\s*9[0-9]|Arc\s*A|Apple\s*M[2-9]/i.test(g)) {
      opt.quality = 3; opt.shadow = 3; opt.model = 3; opt.texture = 3; opt.light = 3; opt.fx = 3; opt.res = 1.25;
    } else if (/swiftshader|llvmpipe|software/i.test(g)) {
      opt.quality = 1; opt.shadow = 1; opt.model = 1; opt.texture = 1; opt.light = 1; opt.fx = 1; opt.res = .75;
    } else {
      opt.quality = 2; opt.shadow = 2; opt.model = 2; opt.texture = 2; opt.light = 2; opt.fx = 2; opt.res = 1.0;
    }
  }
  function mkProg(vs, fs) {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const sh = gl.createShader(type); gl.shaderSource(sh, src); gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(sh) || 'shader compile');
      gl.attachShader(p, sh); gl.deleteShader(sh);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p) || 'program link');
    return p;
  }
  function mkUni(p, list) { const o = { p }; for (const n of list) o[n] = gl.getUniformLocation(p, n); return o; }
  function mkTex(unit, linear) {
    const tx = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, tx);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, linear ? gl.LINEAR : gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, linear ? gl.LINEAR : gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    return tx;
  }
  function makeTarget(w, h, hdr, depth) {
    const fbo = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fbo);
    const tex = gl.createTexture(); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texImage2D(gl.TEXTURE_2D, 0, hdr ? gl.RGBA16F : gl.RGBA8, w, h, 0, gl.RGBA, hdr ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, tex, 0);
    let drb = null;
    if (depth) {
      drb = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, drb);
      gl.renderbufferStorage(gl.RENDERBUFFER, gl.DEPTH24_STENCIL8, w, h);
      gl.framebufferRenderbuffer(gl.FRAMEBUFFER, gl.DEPTH_STENCIL_ATTACHMENT, gl.RENDERBUFFER, drb);
    }
    const ok = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE;
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    return { fbo, tex, drb, w, h, ok };
  }
  function ensureTargets(w, h) {
    w = Math.max(1, Math.round(w)); h = Math.max(1, Math.round(h));
    if (targets && targets.w === w && targets.h === h) return;
    if (targets) {
      for (const k of ['scene', 'bloomA', 'bloomB', 'ldr']) {
        const t = targets[k];
        if (t) { try { gl.deleteFramebuffer(t.fbo); gl.deleteTexture(t.tex); if (t.drb) gl.deleteRenderbuffer(t.drb); } catch {} }
      }
    }
    const hdr = !!(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'));
    const hw = Math.max(1, Math.floor(w / 2)), hh = Math.max(1, Math.floor(h / 2));
    targets = { w, h, hdr, scene: makeTarget(w, h, hdr, true), bloomA: makeTarget(hw, hh, hdr, false), bloomB: makeTarget(hw, hh, hdr, false), ldr: makeTarget(w, h, false, false) };
    if (!targets.scene.ok) targets = null;
  }

  function gpu() {
    if (failed || lost) return false;
    if (boot) return true;
    try {
      gl = canvas.getContext('webgl2', { alpha: false, antialias: false, powerPreference: 'high-performance', stencil: true, depth: true, preserveDrawingBuffer: false });
      if (!gl) throw Error('WebGL 2 不可用');
      const ext = gl.getExtension('WEBGL_debug_renderer_info');
      adapter = gl.getParameter(ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER);
      autoTune();
      timer = gl.getExtension('EXT_disjoint_timer_query_webgl2');
      progs = {
        scene: mkUni(mkProg(SCENE_VS, SCENE_FS), ['camera', 'quality', 'env', 'flash', 'grain', 'shadow']),
        ground: mkUni(mkProg(PLANE_VS, PLANE_FS), ['camera', 'quality', 'env', 'flash', 'grain', 'mapTex', 'dims']),
        sprite: mkUni(mkProg(SPRITE_VS, SPRITE_FS), ['camera']),
        beam: mkUni(mkProg(BEAM_VS, BEAM_FS), ['camera', 'time']),
        bright: mkUni(mkProg(FULL_VS, BRIGHT_FS), ['tex', 'texel']),
        blur: mkUni(mkProg(FULL_VS, BLUR_FS), ['tex', 'dir']),
        comp: mkUni(mkProg(FULL_VS, COMP_FS), ['scene', 'bloom', 'texel', 'params', 'cc']),
        fxaa: mkUni(mkProg(FULL_VS, FXAA_FS), ['tex', 'texel']),
      };
      noise = mkTex(0, true);
      const bytes = new Uint8Array(65536); let r = 123;
      for (let i = 0; i < bytes.length; i++) { r = (Math.imul(r, 1664525) + 1013904223) >>> 0; bytes[i] = r >>> 24; }
      gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, noise);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 256, 256, 0, gl.RED, gl.UNSIGNED_BYTE, bytes);
      mapTex = mkTex(2, false);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, 1, 1, 0, gl.RED, gl.UNSIGNED_BYTE, new Uint8Array(1));

      // 持久化粒子/光束 VAO（彻底消除每帧 createVertexArray/deleteVertexArray 泄漏）
      spriteBuf = gl.createBuffer();
      spriteVao = gl.createVertexArray();
      gl.bindVertexArray(spriteVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, spriteBuf);
      for (let i = 0; i < 4; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, i === 3 ? 2 : 4, gl.FLOAT, false, 56, i * 16); }

      beamBuf = gl.createBuffer();
      beamVao = gl.createVertexArray();
      gl.bindVertexArray(beamVao);
      gl.bindBuffer(gl.ARRAY_BUFFER, beamBuf);
      for (let i = 0; i < 4; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, i === 3 ? 2 : 4, gl.FLOAT, false, 56, i * 16); }
      gl.bindVertexArray(null);

      boot = true;
      return true;
    } catch (err) {
      failed = err.message;
      console.warn('WebGL2 init fallback:', failed);
      return false;
    }
  }

  function mesh(kind, name, lod) {
    const key = kind + name + lod;
    if (cache.has(key)) return cache.get(key);
    const model = build(kind, name, lod);
    const vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    const geom = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, geom); gl.bufferData(gl.ARRAY_BUFFER, model, gl.STATIC_DRAW);
    for (let i = 0; i < 3; i++) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, [3, 3, 4][i], gl.FLOAT, false, 40, [0, 12, 24][i]); }
    const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.bufferData(gl.ARRAY_BUFFER, 12 * 64, gl.DYNAMIC_DRAW);
    for (let i = 0; i < 3; i++) { gl.enableVertexAttribArray(3 + i); gl.vertexAttribPointer(3 + i, 4, gl.FLOAT, false, 48, i * 16); gl.vertexAttribDivisor(3 + i, 1); }
    gl.bindVertexArray(null);
    const o = { vao, buf, count: model.length / 10, inst: [], instCount: 0, kind, name, lod };
    cache.set(key, o);
    return o;
  }
  function add(models, kind, name, lod, x, y, angle, scale, col, team, kit, flash, glow, shield) {
    const o = mesh(kind, name, lod);
    models.add(o);
    o.inst.push(x, y, angle, scale, col[0], col[1], col[2], team, kit, flash || 0, glow || 0, shield || 0);
  }

  /* 静态墙体仅在地图变化时上传 GPU，后续每帧零拷贝直接 drawArraysInstanced */
  function tiles(grid, cols, rows) {
    const size = cols * rows;
    if (!field || field.cols !== cols || field.rows !== rows || field.detail !== opt.texture) {
      field = { cols, rows, detail: opt.texture, data: new Uint8Array(size), walls: [], dirty: true };
    }
    let dirty = field.dirty;
    for (let i = 0; i < size; i++) if (field.data[i] !== grid[i]) { field.data[i] = grid[i]; dirty = true; }
    if (!dirty) return;
    field.dirty = false;
    gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, mapTex);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, cols, rows, 0, gl.RED, gl.UNSIGNED_BYTE, field.data);
    field.walls = [];
    const wallBufs = { 1: [], 2: [] };
    for (let i = 0; i < size; i++) {
      const ty = grid[i]; if (ty !== 1 && ty !== 2) continue;
      wallBufs[ty].push((i % cols) * 32 + 16, Math.floor(i / cols) * 32 + 16, 0, 1, 0, 0, 0, 0, ty === 1 ? 0 : 1, 0, 0, 0);
    }
    for (const ty of [1, 2]) {
      const arr = wallBufs[ty];
      if (!arr.length) continue;
      const item = mesh(ty === 1 ? 'brick' : 'steel', '', opt.texture);
      item.instCount = arr.length / 12;
      gl.bindBuffer(gl.ARRAY_BUFFER, item.buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(arr), gl.STATIC_DRAW);
      field.walls.push(item);
    }
  }

  function resize(w, h) {
    w = Math.max(1, Math.round(w)); h = Math.max(1, Math.round(h));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  }
  function beginFrame(w, h) {
    gl.bindFramebuffer(gl.FRAMEBUFFER, targets.scene.fbo);
    gl.viewport(0, 0, w, h);
    gl.disable(gl.SCISSOR_TEST);
    gl.colorMask(true, true, true, true); gl.depthMask(true);
    gl.clearColor(.014, .024, .036, 1); gl.clearDepth(1); gl.clearStencil(0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
  }
  function finishFrame(w, h) {
    const hw = targets.bloomA.w, hh = targets.bloomA.h, q = opt.quality;
    gl.disable(gl.DEPTH_TEST); gl.disable(gl.STENCIL_TEST); gl.disable(gl.BLEND);
    gl.bindFramebuffer(gl.FRAMEBUFFER, targets.bloomA.fbo); gl.viewport(0, 0, hw, hh);
    gl.useProgram(progs.bright.p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, targets.scene.tex);
    gl.uniform1i(progs.bright.tex, 0); gl.uniform2f(progs.bright.texel, 1 / w, 1 / h);
    gl.bindVertexArray(null); gl.drawArrays(gl.TRIANGLES, 0, 3);
    const passes = q >= 2 ? 2 : 1;
    for (let i = 0; i < passes; i++) {
      gl.bindFramebuffer(gl.FRAMEBUFFER, targets.bloomB.fbo); gl.viewport(0, 0, hw, hh);
      gl.useProgram(progs.blur.p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, targets.bloomA.tex);
      gl.uniform1i(progs.blur.tex, 0); gl.uniform2f(progs.blur.dir, 1 / hw, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, targets.bloomA.fbo);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, targets.bloomB.tex);
      gl.uniform1i(progs.blur.tex, 0); gl.uniform2f(progs.blur.dir, 0, 1 / hh);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    gl.bindFramebuffer(gl.FRAMEBUFFER, targets.ldr.fbo); gl.viewport(0, 0, w, h);
    gl.useProgram(progs.comp.p);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, targets.scene.tex); gl.uniform1i(progs.comp.scene, 0);
    gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, targets.bloomA.tex); gl.uniform1i(progs.comp.bloom, 1);
    gl.uniform2f(progs.comp.texel, 1 / w, 1 / h);
    const exposure = q >= 3 ? 1.07 : q >= 2 ? 1.05 : 1.02;
    gl.uniform4f(progs.comp.params, exposure, q >= 1 ? .78 : 0, .020, .30);
    gl.uniform4f(progs.comp.cc, 1.14, 1.10, q >= 2 ? .0010 : 0, envTime || 0);
    gl.bindVertexArray(null); gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, h);
    if (q >= 1) {
      gl.useProgram(progs.fxaa.p); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, targets.ldr.tex);
      gl.uniform1i(progs.fxaa.tex, 0); gl.uniform2f(progs.fxaa.texel, 1 / w, 1 / h);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    } else {
      gl.bindFramebuffer(gl.READ_FRAMEBUFFER, targets.ldr.fbo); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, null);
      gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    }
  }

  /* ---------- 粒子与光束批处理（零 VAO 重建） ---------- */
  const addSprites = [], smokeSprites = [], beamList = [], lightList = [];
  const spr = (x, y, size, rot, c, a, shape, stretch, tilt) => addSprites.push(x, y, size, rot, c[0], c[1], c[2], a, shape, stretch || 0, tilt || 0, 0);
  const smoke = (x, y, size, rot, c, a) => smokeSprites.push(x, y, size, rot, c[0], c[1], c[2], a, 2, 0, 0, 0);
  const beam = (x1, y1, x2, y2, w, c, a, mode, seed) => beamList.push(x1, y1, x2, y2, c[0], c[1], c[2], a, w, mode || 0, seed || 0, envTime);
  const light = (x, y, p) => { if (p > 0.05) lightList.push([x, y, p]); };

  const CX = [-1, 1, 1, -1, -1, 1], CY = [-1, -1, 1, -1, 1, 1];
  const BT = [0, 1, 1, 0, 0, 1], BS = [-1, -1, 1, -1, 1, 1];

  function drawSprites(list) {
    const n = list.length / 12;
    if (!n) return;
    const need = n * 84;
    if (spriteScratch.length < need) spriteScratch = new Float32Array(Math.ceil(need * 1.5));
    const out = spriteScratch;
    for (let i = 0; i < n; i++) {
      const o = i * 12, p = i * 84;
      for (let v = 0; v < 6; v++) {
        const q = p + v * 14;
        for (let k = 0; k < 12; k++) out[q + k] = list[o + k];
        out[q + 12] = CX[v]; out[q + 13] = CY[v];
      }
    }
    gl.useProgram(progs.sprite.p);
    gl.uniform4f(progs.sprite.camera, camCur[0], camCur[1], camCur[2], camCur[3]);
    gl.bindVertexArray(spriteVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, spriteBuf);
    gl.bufferData(gl.ARRAY_BUFFER, out.subarray(0, need), gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.TRIANGLES, 0, n * 6);
    gl.bindVertexArray(null);
    perf.draws++; perf.inst += n;
  }

  function drawBeams() {
    const n = beamList.length / 12;
    if (!n) return;
    const need = n * 84;
    if (beamScratch.length < need) beamScratch = new Float32Array(Math.ceil(need * 1.5));
    const out = beamScratch;
    for (let i = 0; i < n; i++) {
      const o = i * 12, p = i * 84;
      for (let v = 0; v < 6; v++) {
        const q = p + v * 14;
        for (let k = 0; k < 12; k++) out[q + k] = beamList[o + k];
        out[q + 12] = BT[v]; out[q + 13] = BS[v];
      }
    }
    gl.useProgram(progs.beam.p);
    gl.uniform4f(progs.beam.camera, camCur[0], camCur[1], camCur[2], camCur[3]);
    gl.uniform1f(progs.beam.time, envTime);
    gl.bindVertexArray(beamVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, beamBuf);
    gl.bufferData(gl.ARRAY_BUFFER, out.subarray(0, need), gl.DYNAMIC_DRAW);
    gl.drawArrays(gl.TRIANGLES, 0, n * 6);
    gl.bindVertexArray(null);
    perf.draws++; perf.inst += n;
  }

  function flushFX() {
    gl.disable(gl.DEPTH_TEST); gl.disable(gl.STENCIL_TEST);
    if (beamList.length) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); drawBeams(); }
    if (addSprites.length) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); drawSprites(addSprites); }
    if (smokeSprites.length) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); drawSprites(smokeSprites); }
    gl.disable(gl.BLEND);
  }

  /* ---------- 战斗特效（已修复过曝与穿甲光束遮挡） ---------- */
  function fxFire(x, y, ang, team, age) {
    const c = TEAM[team === 1 ? 1 : 0];
    if (age < .13) {
      const k = 1 - age / .13;
      spr(x, y, 22 + 12 * k, ang, mixc(c, [1.5, 1.32, .95], .55), k, 4, 1.65, 0);
      beam(x, y, x + Math.cos(ang) * 32, y + Math.sin(ang) * 32, 7.5 * k + 2, hexRgb('#ffe2a0'), k * .9, 0, x);
      light(x, y, 1.45 * k);
    }
    if (age < .36) {
      const k = age / .36;
      for (let i = 0; i < 3; i++) {
        const a = ang + (rnd(x, y, i) - .5) * .9;
        smoke(x + Math.cos(a) * (10 + k * 24), y + Math.sin(a) * (10 + k * 24), 11 + k * 26, a, [.40, .38, .36], .20 * (1 - k));
      }
    }
  }
  function fxHit(x, y, team, age, inv, power, crit, shielded) {
    const c = (inv || shielded) ? [.48, .86, 1.32] : crit ? [1.65, .72, .22] : TEAM[team === 1 ? 1 : 0];
    if (age < .24) {
      const k = age / .24;
      spr(x, y, (crit ? 28 : 20) + 24 * k, 0, mixc(c, [1.6, 1.4, 1.1], .40), 1 - k, 0, 0, 0);
      spr(x, y, 14 + 16 * k, 0, hexRgb('#ffe6b0'), (1 - k) * .75, 4, 0, 0);
      if (!inv) light(x, y, (power || 1) * .85 * (1 - k));
      const cnt = crit ? 10 : 7;
      for (let i = 0; i < cnt; i++) {
        const a = i * 2.399 + rnd(x, y, i) * 2.2, d = 8 + k * (26 + 30 * rnd(x, y, i + 9));
        spr(x + Math.cos(a) * d, y + Math.sin(a) * d, (crit ? 7.5 : 5.5) - k * 3.5, a, mixc(c, [1.5, 1.3, .95], .48), 1 - k, 1, 2.7, 0);
      }
      if (inv || shielded) spr(x, y, 22 + 18 * k, 0, c, (1 - k) * .58, 3, 0, 0);
    }
  }
  function fxDeath(x, y, team, age, big) {
    const c = TEAM[team === 1 ? 1 : 0], scale = big ? 1.25 : 1;
    if (age < .88) {
      const k = age / .88;
      for (let i = 0; i < 9; i++) {
        const a = i * 2.399 + rnd(x, y, i) * 1.8, d = (i < 3 ? 6 : 16 + 44 * rnd(x, y, i + 3)) * k * scale;
        const sz = (i < 3 ? 40 : 22 + 30 * rnd(x, y, i + 7)) * (1 - .55 * k) * scale;
        const fc = i < 3 ? mixc([1.7, 1.22, .56], c, .25) : mixc(mixc(c, [1.55, .54, .12], .45), [1.1, .46, .12], .25 * k);
        spr(x + Math.cos(a) * d, y + Math.sin(a) * d - 5 * k * scale, sz, a, fc, (1 - k) * (i < 3 ? .9 : .68), i < 3 ? 0 : (i % 2 ? 2 : 0), 0, 0);
      }
      for (let i = 0; i < 2; i++) spr(x, y, (48 + 78 * k + i * 26) * scale, 0, i ? [1.4, .80, .28] : c, (1 - k) * (i ? .42 : .68), 3, 0, 0);
      for (let i = 0; i < 12; i++) {
        const a = i * .524 + rnd(x, y, i + 20) * 1.4, d = 14 + 74 * k * (.4 + .6 * rnd(x, y, i + 31));
        spr(x + Math.cos(a) * d, y + Math.sin(a) * d, 6.5 * (1 - k) + 1, a, [1.5, 1.05, .52], (1 - k) * .88, 1, 3.0, 0);
      }
    }
    if (age < 1.6) {
      const k = Math.min(1, age / 1.6);
      for (let i = 0; i < 10; i++) {
        const a = i * 1.7 + rnd(x, y, i + 40) * 1.2, d = (10 + 44 * k) * scale;
        smoke(x + Math.cos(a) * d, y + Math.sin(a) * d - (16 + 32 * k) * scale, (20 + 38 * k) * scale, a, i % 3 ? [.20, .19, .18] : [.30, .24, .19], (.38 + (i % 2) * .10) * (1 - k));
      }
    }
    if (age < .48) light(x, y, 2.8 * (1 - age / .48) * scale);
  }
  function fxCast(name, a, age, view) {
    if (!a || age < 0 || age > 1.2) return;
    const c = rgb(SKILL_COL[name] || '#9fe8ff'), k = Math.min(1, age / 1.2), fade = Math.max(0, 1 - k);
    const ang = (a.turret || 0) * Math.PI / 180, ca = Math.cos(ang), sa = Math.sin(ang);
    const team = a.team | 0;
    const mates = (view.tanks || []).filter(t => t && t.alive && !t.hidden && (t.team | 0) === team);
    const foes = (view.tanks || []).filter(t => t && t.alive && !t.hidden && (t.team | 0) !== team);
    const nearest = foes.sort((p, q) => Math.hypot(p.x - a.x, p.y - a.y) - Math.hypot(q.x - a.x, q.y - a.y))[0];
    const ring = (r, alpha) => spr(a.x, a.y, r, 0, c, alpha, 3, 0, 0);
    switch (name) {
      case '冲刺':
        for (let i = 0; i < 6; i++) {
          const o = (i - 2.5) * 5.2;
          beam(a.x - ca * (14 + age * 40) - sa * o, a.y - sa * (14 + age * 40) + ca * o, a.x - ca * (2 + age * 20) - sa * o, a.y - sa * (2 + age * 20) + ca * o, 2.8, c, fade * .85, 1, i);
        }
        ring(18 + age * 30, fade * .52);
        break;
      case '抢修': case '战地医院': case '维修波': {
        const R = name === '战地医院' ? 150 : name === '维修波' ? 110 : 58;
        ring(R * (.28 + .72 * k), fade * .68);
        for (const m of mates) {
          if (Math.hypot(m.x - a.x, m.y - a.y) > R + 20) continue;
          const al = name === '抢修' && m !== a ? .18 : fade * .62;
          beam(a.x, a.y, m.x, m.y, 2.8, c, al, 1, m.idx || 0);
          spr(m.x, m.y, 22 + 8 * Math.sin(age * 8), 0, c, fade * .55, 3, 0, 0);
        }
        break;
      }
      case '加速装填':
        spr(a.x, a.y, 24 + age * 8, age * 6, c, fade * .75, 3, 0, 0);
        for (let i = 0; i < 6; i++) { const aa = ang + (i - 2.5) * .32; spr(a.x + Math.cos(aa) * (20 + age * 28), a.y + Math.sin(aa) * (20 + age * 28), 7, aa, c, fade * .82, 1, 2.2, 0); }
        light(a.x, a.y, fade * .55);
        break;
      case '侦测': case '全域扫描': {
        const R = name === '全域扫描' ? 280 : 185;
        for (let i = 0; i < 3; i++) { const rr = R * ((age * 1.1 + i * .16) % 1); spr(a.x, a.y, rr, 0, c, (1 - rr / R) * .68, 3, 0, 0); }
        light(a.x, a.y, fade * .65);
        break;
      }
      case '牵引网':
        if (nearest) {
          beam(a.x, a.y, nearest.x, nearest.y, 3.8, c, fade * .72, 2, 3);
          spr(nearest.x, nearest.y, 24 + age * 10, age * 2, c, fade * .65, 3, 0, 0);
        }
        ring(28 + age * 18, fade * .48);
        break;
      case '穿甲':
        // 精致炮口充能脉冲 + 短程战术激光瞄准线（不再拉出 640px 过曝白条）
        beam(a.x + ca * 14, a.y + sa * 14, a.x + ca * 115, a.y + sa * 115, 3.2, hexRgb('#8be8ff'), fade * .76, 0, 2);
        ring(18 + age * 22, fade * .68);
        spr(a.x + ca * 26, a.y + sa * 26, 18 * fade + 6, ang, c, fade * .85, 4, 2.2, 0);
        light(a.x + ca * 28, a.y + sa * 28, fade * .75);
        break;
      case '猎杀':
        if (nearest) {
          beam(a.x, a.y, nearest.x, nearest.y, 2.4, c, fade * .52, 0, 1);
          spr(nearest.x, nearest.y, 28 + 10 * Math.sin(age * 10), 0, c, fade * .72, 3, 0, 0);
        }
        ring(22 + age * 26, fade * .45);
        break;
      case '弹幕':
        for (let i = 0; i < 10; i++) { const aa = ang + (i - 4.5) * .12, d = 18 + age * (80 + i * 7); spr(a.x + Math.cos(aa) * d, a.y + Math.sin(aa) * d, 9.5 - i * .35, aa, c, fade * .85, 1, 2.8, 0); }
        light(a.x + ca * 26, a.y + sa * 26, fade * .95);
        break;
      case '屏障': case '钢铁长城': {
        const R = name === '钢铁长城' ? 54 : 38;
        spr(a.x, a.y - 6, R * (.72 + .22 * k), 0, c, fade * .52 + .12, 3, 0, 0);
        spr(a.x, a.y - 6, R * (.48 + .14 * k), 0, c, fade * .30, 0, 0, 0);
        break;
      }
      case '脉冲场':
        for (let i = 0; i < 3; i++) spr(a.x, a.y, 36 + (age * 1.15 + i * .2) * 155, 0, c, fade * .58 * (1 - i * .22), 3, 0, 0);
        light(a.x, a.y, fade * .82);
        break;
      case '震荡炮':
        for (let i = 0; i < 3; i++) { const d = 28 + age * 220 + i * 20; spr(a.x + ca * d, a.y + sa * d, 22 + i * 8 + age * 28, ang, c, fade * .56 * (1 - i * .2), 3, 0, 0); }
        beam(a.x, a.y, a.x + ca * 200, a.y + sa * 200, 14, c, fade * .45, 0, 4);
        light(a.x + ca * 50, a.y + sa * 50, fade * 1.35);
        break;
      case '超频': case '总攻':
        for (let i = 0; i < 3; i++) spr(a.x, a.y, 34 + i * 11 + 5 * Math.sin(age * 8 + i), 0, c, fade * .45, 3, 0, 0);
        light(a.x, a.y, fade * .95);
        break;
      case '赏金增援':
        beam(a.x, a.y - 210, a.x, a.y, 26, c, fade * .62, 1, 8);
        spr(a.x, a.y, 42 + 22 * k, 0, c, fade * .55, 3, 0, 0);
        break;
      default:
        ring(26 + age * 30, fade * .55);
        light(a.x, a.y, fade * .6);
    }
  }

  function uploadDynamic(o) {
    const len = o.inst.length;
    if (instScratch.length < len) instScratch = new Float32Array(Math.ceil(len * 1.5));
    instScratch.set(o.inst);
    gl.bindBuffer(gl.ARRAY_BUFFER, o.buf);
    gl.bufferData(gl.ARRAY_BUFFER, instScratch.subarray(0, len), gl.DYNAMIC_DRAW);
  }

  function drawWorld(cp, cols, rows, t, heroMode, models, wallList, flashArr, shadowN) {
    camCur = cp;
    const w = canvas.width, h = canvas.height;
    envTime = t;
    beginFrame(w, h);
    gl.disable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.disable(gl.STENCIL_TEST);
    gl.useProgram(progs.ground.p);
    gl.uniform4fv(progs.ground.camera, cp);
    gl.uniform4f(progs.ground.env, t, heroMode ? 1 : 0, opt.theme, opt.shadow);
    gl.uniform4f(progs.ground.quality, opt.texture, opt.light, 0, 0);
    gl.uniform3fv(progs.ground.flash, flashArr);
    gl.uniform1i(progs.ground.grain, 0); gl.uniform1i(progs.ground.mapTex, 2);
    gl.uniform2f(progs.ground.dims, cols, rows);
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, noise);
    gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, mapTex);
    gl.bindVertexArray(null); gl.drawArrays(gl.TRIANGLES, 0, 3);

    // 预上传动态模型缓冲（阴影与本体共享同一次上传）
    for (const o of models) { if (o.inst.length) uploadDynamic(o); }

    const wallItems = wallList || [];
    if ((shadowN > 0 || heroMode) && (wallItems.length || models.size)) {
      gl.enable(gl.STENCIL_TEST); gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.stencilFunc(gl.EQUAL, 0, 255); gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR);
      gl.useProgram(progs.scene.p);
      gl.uniform4fv(progs.scene.camera, cp); gl.uniform4f(progs.scene.env, t, heroMode ? 1 : 0, opt.theme, opt.shadow);
      gl.uniform4f(progs.scene.quality, opt.texture, opt.light, 0, 0); gl.uniform3fv(progs.scene.flash, flashArr);
      gl.uniform1i(progs.scene.grain, 0);
      const n = heroMode ? (opt.shadow > 0 ? 2 : 0) : Math.min(2, shadowN);
      for (let k = 0; k < n; k++) {
        if (k) gl.clear(gl.STENCIL_BUFFER_BIT);
        gl.uniform1f(progs.scene.shadow, .72 + .2 * k);
        for (const o of wallItems) {
          if (!o.instCount) continue;
          gl.bindVertexArray(o.vao);
          gl.drawArraysInstanced(gl.TRIANGLES, 0, o.count, o.instCount);
          perf.draws++;
        }
        for (const o of models) {
          if (!o.inst.length) continue;
          gl.bindVertexArray(o.vao);
          gl.drawArraysInstanced(gl.TRIANGLES, 0, o.count, o.inst.length / 12);
          perf.draws++;
        }
      }
      gl.disable(gl.STENCIL_TEST); gl.disable(gl.BLEND);
    }

    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); gl.depthMask(true); gl.disable(gl.BLEND);
    gl.useProgram(progs.scene.p);
    gl.uniform4fv(progs.scene.camera, cp); gl.uniform4f(progs.scene.env, t, heroMode ? 1 : 0, opt.theme, opt.shadow);
    gl.uniform4f(progs.scene.quality, opt.texture, opt.light, 0, 0); gl.uniform3fv(progs.scene.flash, flashArr);
    gl.uniform1i(progs.scene.grain, 0); gl.uniform1f(progs.scene.shadow, 0);
    for (const o of wallItems) {
      if (!o.instCount) continue;
      gl.bindVertexArray(o.vao);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, o.count, o.instCount);
      perf.draws++; perf.inst += o.instCount; perf.tris += (o.count / 3) * o.instCount;
    }
    for (const o of models) {
      if (!o.inst.length) continue;
      const cnt = o.inst.length / 12;
      gl.bindVertexArray(o.vao);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, o.count, cnt);
      perf.draws++; perf.inst += cnt; perf.tris += (o.count / 3) * cnt;
      o.inst.length = 0;
    }
    gl.bindVertexArray(null);
    flushFX();
    finishFrame(w, h);
  }

  /* ---------- 主菜单 3D 机库 ---------- */
  function hero(now) {
    if (!menu) return;
    if (!gpu()) { fallback(); return; }
    canvas.hidden = false;
    const w = innerWidth, h = innerHeight, small = w < 760;
    const scale = Math.min(w / (small ? 52 : 90), h / (small ? 75 : 49));
    const ratio = Math.min(1.5, devicePixelRatio || 1);
    resize(w * ratio, h * ratio);
    ensureTargets(canvas.width, canvas.height);
    if (!targets) { fallback(); return; }
    timerPoll();
    const t0 = performance.now();
    const t = opt.motion ? now * .001 : 0;
    const models = new Set();
    const kit = names[heroKit], base = PAL[kit] || [.61, .73, .79];
    const angle = 2.44 + Math.sin(t * .32) * .075 + heroAngle;
    add(models, 'hull', kit, 3, 0, 0, angle, 1, base, 0, heroKit, 0, 0, 0);
    add(models, 'gun', kit, 3, 0, 0, angle + .22 + Math.sin(t * .46) * .145, 1, base, 0, heroKit, 0, 0, 0);
    addSprites.length = smokeSprites.length = beamList.length = lightList.length = 0;
    if (opt.fx > 0) {
      for (let i = 0; i < 20; i++) {
        const ax = (rnd(i, 1, 2) - .5) * 120, ay = (rnd(i, 3, 4) - .5) * 62;
        const ph = (t * (.18 + rnd(i, 5, 1) * .3) + rnd(i, 6, 2)) % 1;
        spr(ax, ay - ph * 26, .45 + rnd(i, 7, 3) * .8, 0, [1.2, .72, .26], (1 - ph) * .36, 0, 1.5, 0);
      }
    }
    const cp = [small ? 0 : -w * .178 / scale, small ? h * .143 / scale : -h * .087 / scale, 2 * scale / w, -2 * scale / h];
    const flashArr = new Float32Array(MAXL * 3);
    timerStart(); drawWorld(cp, 1, 1, t, true, models, null, flashArr, 2); timerEnd();
    perf.cpuMs = +(performance.now() - t0).toFixed(2);
  }

  /* ---------- 战场 3D 渲染 ---------- */
  function resolveTankStyle(tank, i, view) {
    let kit = tank.kit || (view.battle && view.battle.kits && view.battle.kits[i]) || (view.meta && view.meta[i] && view.meta[i].kit) || names[i % names.length];
    if (!PAL[kit]) kit = '游骑';
    let c = tank.color ? rgb(tank.color) : PAL[kit];
    if (!c || !isFinite(c[0])) c = PAL[kit];
    const l = (c[0] + c[1] + c[2]) / 3;
    c = [l + (c[0] - l) * 1.38, l + (c[1] - l) * 1.38, l + (c[2] - l) * 1.38].map(v => Math.max(.06, Math.min(1.15, (v - .5) * 1.1 + .5)));
    return { kit, c, kitIdx: KIT_IDX[kit] || 0 };
  }

  function battle(view, cam, cols, rows, visible) {
    in3D = false;
    if (menu || !opt.deluxe || !gpu()) { if (!menu && canvas) canvas.hidden = true; return false; }
    const ref = el('cv');
    if (!ref) return false;
    resize(ref.width, ref.height);
    canvas.hidden = false;
    ensureTargets(canvas.width, canvas.height);
    if (!targets) { canvas.hidden = true; return false; }
    timerPoll();
    perf = { gpuMs: lastGpuMs, cpuMs: 0, draws: 0, inst: 0, tris: 0, res: [canvas.width, canvas.height], cap: opt.cap || 0, refresh: refreshHz, gpu: adapter };
    const t0 = performance.now();
    // 使用真实 CSS 宽高（修复原版 h = w * 2 / 3 硬编码错位问题）
    const w = ref.clientWidth || 960, h = ref.clientHeight || (w * 2 / 3);
    const sx = cam.sx, sy = cam.sy;
    const t = view.time || 0;
    const shx = cam.shakeX || 0, shy = cam.shakeY || 0;
    const cp = [cam.x + (w * .5 - cam.ox - shx) / sx, cam.y + (h * .5 - cam.oy - shy) / sy, 2 * sx / w, -2 * sy / h];
    tiles(view.grid, cols, rows);
    addSprites.length = smokeSprites.length = beamList.length = lightList.length = 0;
    const models = new Set();
    const vis = visible || (() => true);
    const tanks = view.tanks || [], meta = view.meta || [], unitArr = (view.battle && view.battle.units) || [];
    const lod = Math.min(opt.model, sx < .64 ? 1 : sx < 1.35 ? 2 : 3);

    const flash = new Float32Array(MAXL * 3);
    const fxList = view.fx || [];
    const kick = {}, hitFlash = {};
    for (const e of fxList) {
      if (!e || !Number.isFinite(e.x) || !Number.isFinite(e.y)) continue;
      if (visible && !vis(e)) continue;
      const at = (e.at != null) ? e.at : ((e.t != null ? e.t : 0) / (view.kind === 'royale' ? 1 : 60));
      const age = t - at; if (age < 0 || age > 1.45) continue;
      if (e.type === 'fire') {
        if (e.who != null) kick[e.who] = Math.max(kick[e.who] || 0, 3.8 * Math.max(0, 1 - age / .18));
        const team = (e.team != null ? e.team : (meta[e.who] && meta[e.who].team)) | 0;
        fxFire(e.x, e.y, (e.a != null ? e.a : 0) * Math.PI / 180, team, age);
      } else if (e.type === 'hit') {
        const team = (meta[e.by] && meta[e.by].team) | 0;
        if (e.who != null && age < .22) hitFlash[e.who] = Math.max(hitFlash[e.who] || 0, 1 - age / .22);
        fxHit(e.x, e.y, team, age, !!e.inv, Math.min(2.2, .5 + (e.dmg || 0) * .03), !!e.crit, (e.shielded || 0) > 0.5);
      } else if (e.type === 'death' || e.type === 'kill' || e.type === 'storm_death') {
        const team = (e.team != null ? e.team : (meta[e.who] && meta[e.who].team)) | 0;
        fxDeath(e.x, e.y, team, age, e.type === 'storm_death');
      } else if (e.type === 'brick') {
        if (age < .42) {
          const k = age / .42, cb = [.78, .42, .24];
          for (let i = 0; i < 8; i++) {
            const a = i * .785 + rnd(e.x, e.y, i) * 1.2, d = 6 + k * (28 + 24 * rnd(e.x, e.y, i + 5));
            spr(e.x + Math.cos(a) * d, e.y + Math.sin(a) * d + 16 * k * k, 8.5 * (1 - .45 * k), a, mixc(cb, [1.2, .9, .7], .25), (1 - k) * .88, 1, 2.2, 0);
          }
          smoke(e.x, e.y, 14 + 20 * k, 0, [.42, .32, .26], (1 - k) * .28);
        }
      } else if (e.type === 'wall' || e.type === 'bounce') {
        if (age < .26) {
          const k = age / .26, c = e.type === 'wall' ? [1.25, 1.2, 1.05] : [.75, .86, 1.0];
          for (let i = 0; i < 6; i++) {
            const a = i * 1.05 + rnd(e.x, e.y, i) * 1.5, d = 5 + k * (18 + 20 * rnd(e.x, e.y, i + 3));
            spr(e.x + Math.cos(a) * d, e.y + Math.sin(a) * d, 4.8 * (1 - k) + 1, a, c, (1 - k) * .9, 1, 2.5, 0);
          }
          if (e.type === 'wall') light(e.x, e.y, .45 * (1 - k));
        }
      } else if (e.type === 'pickup' || e.type === 'powerup_spawn') {
        if (age < .6) {
          const k = age / .6;
          spr(e.x, e.y, 18 + 32 * k, 0, [1.2, .92, .45], (1 - k) * .56, 3, 0, 0);
        }
      }
    }

    for (let i = 0; i < tanks.length; i++) {
      const tk = tanks[i]; if (!tk || tk.hidden || tk.specHidden) continue;
      const unit = unitArr[i];
      if (view.battle && !unit && !tk.is_player && !tk.dummy && !tk.is_dummy) continue;
      const st = resolveTankStyle(tk, i, view);
      if (!tk.alive) {
        if (tk.dummy || tk.is_dummy) continue;
        add(models, 'hull', st.kit, lod, tk.x, tk.y, (tk.angle || 0) * Math.PI / 180, Math.max(.9, Math.min(1.12, Math.sqrt((tk.max_hp || 120) / 120))), [.085, .08, .075], tk.team | 0, st.kitIdx, 0, 0, 0);
        continue;
      }
      if (Math.abs(tk.x - cp[0]) > w * .5 / sx + 64 || Math.abs(tk.y - cp[1]) > h * .5 / sy + 64) continue;
      let glow = 0, shield = 0;
      const stt = (unit && unit.state) || [];
      if (stt.indexOf('无敌') >= 0 || stt.indexOf('增援') >= 0) glow = .85;
      else if (stt.indexOf('超频') >= 0 || stt.indexOf('总攻') >= 0) glow = .50;
      else if (stt.indexOf('屏障') >= 0) shield = .70;
      if ((tk.shield || 0) + (tk.guard || 0) > 0.5) shield = Math.max(shield, .78);
      if (tk.is_player) glow = Math.max(glow, .30);
      const fl = hitFlash[i] || 0;
      const sc = Math.max(1.0, Math.min(1.28, Math.sqrt((tk.max_hp || 120) / 120) * 1.10));
      const ang = (tk.angle || 0) * Math.PI / 180, gun = (tk.turret || 0) * Math.PI / 180, back = kick[i] || 0;
      add(models, 'hull', st.kit, lod, tk.x, tk.y, ang, sc, st.c, tk.team | 0, st.kitIdx, fl, glow, shield);
      add(models, 'gun', st.kit, lod, tk.x - Math.cos(gun) * back, tk.y - Math.sin(gun) * back, gun, sc * .96, st.c, tk.team | 0, st.kitIdx, fl, glow, shield);
      const acc = TEAM[tk.team === 1 ? 1 : 0];
      if (shield > 0) {
        spr(tk.x, tk.y - 5, 38 + 3.5 * Math.sin(t * 5 + i), 0, [.36, .74, 1.15], .32 * shield, 3, 0, 0);
      }
      if (glow > 0) {
        spr(tk.x, tk.y, 32 + 4 * Math.sin(t * 6 + i), 0, acc, .25 * glow, 3, 0, 0);
      }
      if (tk.is_player) spr(tk.x, tk.y, 31, 0, [1.28, 1.02, .52], .15, 3, 0, 0);
    }

    for (const b of (view.bullets || [])) {
      if (!b || !isFinite(b.x) || !isFinite(b.y)) continue;
      if (visible && !vis(b)) continue;
      const c = TEAM[b.team === 1 ? 1 : 0], al = b.alpha == null ? 1 : b.alpha;
      const vx = b.vx || 0, vy = b.vy || 0, sp = Math.hypot(vx, vy);
      if (sp > 20) {
        const len = Math.max(18, Math.min(64, sp * .042)), ux = vx / sp, uy = vy / sp;
        beam(b.x - ux * len, b.y - uy * len, b.x + ux * 4, b.y + uy * 4, 2.2, mixc(c, [1.5, 1.32, .96], .35), al * .88, 0, b.x + b.y);
      }
      spr(b.x, b.y, 7.2, 0, mixc(c, [1.6, 1.4, 1.1], .32), al * .76, 4, 0, 0);
      spr(b.x, b.y, 14, 0, c, al * .22, 0, 0, 0);
    }

    const puTypes = ['speed', 'fire', 'damage', 'heal', 'shield', 'bounce', 'spread', 'freeze', 'invincible', 'magnet'];
    for (const pp of (view.powerups || [])) {
      if (!pp || (visible && !vis(pp))) continue;
      const ty = typeof pp.type === 'number' ? puTypes[pp.type] : pp.type;
      const c = hexRgb(PU_COL[ty] || '#ffd166');
      const pulse = .65 + .35 * Math.sin(t * 4 + (pp.x || 0) * .03);
      spr(pp.x, pp.y, 19 + pulse * 5, 0, c, .52, 0, 0, 0);
      spr(pp.x, pp.y, 12 + pulse * 3, t * .7, c, .76, 4, 1.35, 0);
      beam(pp.x, pp.y - 54, pp.x, pp.y - 4, 6, c, .32 * pulse, 0, pp.x);
      spr(pp.x, pp.y, 19 + 9 * pulse, 0, c, .32, 3, 0, 0);
      light(pp.x, pp.y, .32 * pulse);
    }

    const box = view.battle && view.battle.neutral && view.battle.neutral.box;
    if (box && isFinite(box.x) && isFinite(box.y)) {
      const pr = box.progress || [0, 0], gold = [1.15, .82, .28];
      spr(box.x, box.y, 36 + 5 * Math.sin(t * 4), t * .25, gold, .76, 4, 1.35, 0);
      spr(box.x, box.y, 28 + 7 * Math.sin(t * 3.3), 0, gold, .48, 3, 0, 0);
      beam(box.x, box.y - 98, box.x, box.y, 18, gold, .34 + .10 * Math.sin(t * 5), 0, 3);
      for (let i = 0; i < 2; i++) { const p = pr[i] / 3; if (p > 0) spr(box.x, box.y, 30 + 18 * p, 0, TEAM[i], .52 + .24 * p, 3, 0, 0); }
      if (box.contested) spr(box.x, box.y, 48 + 7 * Math.sin(t * 9), 0, [1.35, .86, .38], .48, 3, 0, 0);
      light(box.x, box.y, .65);
    }

    for (const cast of ((view.battle && view.battle.casts) || [])) {
      if (!cast) continue;
      const a = tanks[cast[1]];
      if (!a || !a.alive || a.hidden || a.specHidden) continue;
      const age = t - cast[0]; if (age < 0 || age > 1.2) continue;
      if (visible && !vis(a)) continue;
      fxCast(cast[2], a, age, view);
    }

    if (opt.fx >= 2) {
      for (let i = 0; i < 12; i++) {
        const ax = cp[0] + (rnd(i, 1, 4) - .5) * (w / sx) * .95, ay = cp[1] + (rnd(i, 2, 5) - .5) * (h / sy) * .95;
        const ph = ((t * (.10 + rnd(i, 3, 6) * .14) + rnd(i, 5, 7)) % 1);
        spr(ax + Math.sin(t * .7 + i) * 14, ay - ph * 28, 2.0 + rnd(i, 6, 8) * 2.0, 0, [1.05, .74, .36], (1 - ph) * .22, 1, 1.8, 0);
      }
    }

    lightList.sort((p, q) => q[2] - p[2]);
    for (let i = 0; i < Math.min(MAXL, lightList.length); i++) {
      flash[i * 3] = lightList[i][0]; flash[i * 3 + 1] = lightList[i][1]; flash[i * 3 + 2] = lightList[i][2];
    }
    timerStart(); drawWorld(cp, cols, rows, t, false, models, field.walls, flash, opt.shadow); timerEnd();
    perf.cpuMs = +(performance.now() - t0).toFixed(2);
    envTime = t;
    in3D = true;
    return true;
  }

  /* ---------- 2D 降级机库预览 ---------- */
  function fallback() {
    if (canvas) canvas.hidden = true;
    const hangar = el('hangar');
    if (!hangar) return;
    let bg = el('flatModel');
    if (!bg) {
      bg = document.createElement('canvas'); bg.id = 'flatModel';
      bg.style.cssText = 'position:absolute;inset:0;width:100%;height:100%';
      hangar.append(bg);
    }
    const key = [innerWidth, innerHeight, heroKit, heroAngle].join();
    if (key === lastMenu) return; lastMenu = key;
    const w = bg.width = innerWidth, h = bg.height = innerHeight, g = bg.getContext('2d'), small = w < 760;
    const scale = Math.min(w / (small ? 48 : 86), h / (small ? 66 : 48));
    g.translate(w * (small ? .5 : .678), h * (small ? .357 : .587)); g.scale(scale, scale);
    g.fillStyle = '#192834'; g.strokeStyle = '#ffb65b'; g.lineWidth = .14;
    g.beginPath(); g.ellipse(0, 0, 23, 12, 0, 0, TAU); g.fill(); g.stroke();
    const faces = [];
    for (const part of ['hull', 'gun']) {
      const m = build(part, names[heroKit], 2), a = 2.52 + heroAngle + (part === 'gun' ? .22 : 0), c = Math.cos(a), s = Math.sin(a);
      for (let i = 0; i < m.length; i += 30) {
        const nx = m[i + 3] * c - m[i + 4] * s, ny = m[i + 3] * s + m[i + 4] * c, nz = m[i + 5];
        if (ny * .86 + nz * .51 < 0) continue;
        const lgt = .47 + .77 * Math.max(0, -.52 * nx - .55 * ny + .75 * nz);
        const col = [0, 1, 2].map(k => Math.min(255, Math.round(m[i + 6 + k] * (m[i + 9] === 1 ? .76 : 1) * 255 * lgt)));
        let depth = 0; const pts = [];
        for (let j = i; j < i + 30; j += 10) {
          const x = m[j], y = m[j + 1], z = m[j + 2], Y = x * s + y * c;
          pts.push([x * c - y * s, Y * .51 - z * .86]); depth += Y * .86 + z * .51;
        }
        faces.push([depth, pts, 'rgb(' + col.join() + ')']);
      }
    }
    faces.sort((a, b) => a[0] - b[0]); g.lineWidth = .042;
    for (const [, pts, col] of faces) { g.fillStyle = g.strokeStyle = col; g.beginPath(); pts.forEach(p => g.lineTo(...p)); g.closePath(); g.fill(); g.stroke(); }
  }

  /* ---------- 主菜单与设置面板（零 DOM 劫持） ---------- */
  let draft = null;
  function showHome() {
    if (game && game.active()) { game.toast('请先结束当前实时对局，再返回主菜单'); return; }
    if (game && game.playing()) { const bp = el('btnPlay'); if (bp) bp.click(); }
    if (game) game.clear();
    menu = true;
    const front = el('front'); if (front) front.hidden = false;
    document.body.classList.add('inMenu');
    const app = $q('.app'); if (app) app.inert = true;
    const hangar = el('hangar'); if (hangar && canvas) hangar.prepend(canvas);
    window.scrollTo(0, 0);
    updateHero(0);
  }
  function enter() {
    menu = false;
    const front = el('front'); if (front) front.hidden = true;
    document.body.classList.remove('inMenu');
    const app = $q('.app'); if (app) app.inert = false;
    const wrap = el('canvasWrap'); if (wrap && canvas) wrap.prepend(canvas);
    if (canvas) canvas.hidden = !opt.deluxe;
    resizeStage();
    if (game) game.resize();
  }
  function updateHero(delta) {
    heroKit = (heroKit + delta + names.length) % names.length;
    const s = el('serial'); if (s) s.textContent = 'MODEL  ' + String(heroKit + 1).padStart(2, '0') + ' / 12';
    const hn = el('heroName'); if (hn) hn.textContent = names[heroKit] + '  ·  ' + roles[heroKit];
    hero(performance.now());
  }
  function idle(g, cols, rows, fleet, slots, t) {
    in3D = false;
    if (menu) return true;
    if (!opt.deluxe || !gpu()) { if (canvas) canvas.hidden = true; return false; }
    const grid = new Uint8Array(cols * rows), tanks = [];
    for (let i = 0; i < grid.length; i++) {
      const x = i % cols, y = (i / cols) | 0, dx = Math.min(x, cols - 1 - x), dy = Math.min(y, rows - 1 - y);
      grid[i] = !dx || !dy ? 2 : dx === 6 && [4, 5, 6].includes(dy) ? 1 : dx === 9 && dy < 6 && dy > 1 ? 2 :
        dx >= 11 && dx <= 13 && dy >= 5 && dy < 8 ? 3 : dx === 10 && dy >= 5 && dy < 8 ? 4 : dx >= 6 && dx <= 8 && dy === 4 ? 1 :
        dx >= 12 && dy === 3 ? 1 : dx >= 7 && dx <= 9 && dy === 9 ? 1 : dx === 6 && dy === 8 ? 4 : 0;
    }
    for (const team of [0, 1]) {
      const id = team ? 'B' : 'A', cars = fleet[id] || [], n = Math.max(1, (slots[id] && slots[id].length) || 0);
      for (let i = 0; i < n; i++) {
        const angle = team ? 180 : 0, k = Math.min(n, 5), col = 3 + (i < 5 ? 1 : -1);
        tanks.push({ x: 32 * (team ? cols - col - .5 : col + .5), y: 32 * (rows / 2 + (i % 5 - (k - 1) / 2) * 2.4), max_hp: 120, team, alive: true, kit: cars[i] || names[(i + team * 3) % 12], angle, turret: angle + 10 * Math.sin(t + i) });
      }
    }
    const ref = el('cv'), w = cols * 32, h = rows * 32;
    const zoom = ref && ref.clientWidth ? ref.clientWidth / w : 0;
    if (!zoom || !battle({ grid, tanks, time: t }, { x: 0, y: 0, sx: zoom, sy: zoom, ox: 0, oy: 0 }, cols, rows, () => true)) return false;
    g.setTransform(g.canvas.width / w, 0, 0, g.canvas.height / h, 0, 0);
    g.clearRect(0, 0, w, h); g.save();
    const grad = g.createLinearGradient(w / 2 - 250, 0, w / 2 + 250, 0);
    grad.addColorStop(0, '#07101c00'); grad.addColorStop(.20, '#07101ce8'); grad.addColorStop(.80, '#07101ce8'); grad.addColorStop(1, '#07101c00');
    g.fillStyle = grad; g.fillRect(w / 2 - 250, h / 2 - 68, 500, 136);
    g.textAlign = 'center'; g.fillStyle = '#ffc065'; g.font = '700 12px Consolas,monospace';
    g.fillText('T A C T I C A L   D E P L O Y M E N T', w / 2, h / 2 - 36);
    g.fillStyle = '#f4f8fb'; g.font = '900 32px "Microsoft YaHei",sans-serif';
    g.fillText('战前部署就绪', w / 2, h / 2 + 6);
    g.fillStyle = '#b9d2de'; g.font = '14px "Microsoft YaHei",sans-serif';
    g.fillText('阵容示意  ·  ' + (slots.A ? slots.A.length : 1) + ' vs ' + (slots.B ? slots.B.length : 1) + '  ·  点击左侧「开始对局」立即开战', w / 2, h / 2 + 40);
    g.restore();
    return true;
  }

  function fx(g, e, age, duration) {
    if (!opt.deluxe || !opt.fx || in3D || !Number.isFinite(e.x) || !Number.isFinite(e.y) || !(age >= 0 && age < duration)) return;
    const boom = ['death', 'kill', 'storm_death'].includes(e.type), muzzle = e.type === 'fire';
    if (!boom && !muzzle && !['hit', 'brick', 'wall', 'bounce'].includes(e.type)) return;
    const k = age / duration, fade = 1 - k, size = boom ? 56 : muzzle ? 28 : 20;
    g.save(); g.translate(e.x, e.y); g.globalCompositeOperation = 'lighter';
    const glow = g.createRadialGradient(0, 0, 0, 0, 0, size);
    glow.addColorStop(0, '#fff6d1'); glow.addColorStop(.22, '#ffa336'); glow.addColorStop(1, '#ff420000');
    g.globalAlpha = fade * fade * .66; g.fillStyle = glow; g.fillRect(-size, -size, 2 * size, 2 * size);
    g.restore();
  }

  function resizeStage() {
    if (!stage || !el('canvasWrap')) return;
    const extra = stage.offsetHeight - el('canvasWrap').offsetHeight;
    const px = Math.round(stage.getBoundingClientRect().top + scrollY + extra + 15);
    if (px > 0) stage.style.setProperty('--allow', Math.min(px, innerHeight * .52) + 'px');
  }

  function activate() {
    const look = el('look');
    if (look && look.querySelector('small')) look.querySelector('small').textContent = opt.deluxe ? '豪华 3D' : '轻量 2D';
    const fs = el('frontStatus');
    if (fs) fs.textContent = (opt.deluxe ? '豪华 3D 渲染' : '轻量 2D 矢量') + '  /  浏览器内完整引擎';
    if (!menu && canvas) { canvas.hidden = !opt.deluxe; in3D = false; }
    if (opt.deluxe && (!boot || lost) && !gpu() && game) game.toast('WebGL 2 不可用，已自动切换为 2D 矢量画面');
    resizeStage();
    if (game) game.resize();
  }

  const settings = [
    ['shadow', '阴影渲染', presets], ['model', '模型精度', presets],
    ['texture', '地表材质', presets], ['light', '动态光照', presets], ['fx', '爆炸与粒子', presets],
    ['theme', '战场色调', ['荒原', '赤沙', '冷锋']],
    ['res', '渲染倍率', ['75%', '100%', '125%', '150%'], [.75, 1, 1.25, 1.5]],
    ['cap', '帧率上限', ['60 FPS', '90 FPS', '120 FPS', '144 FPS', '不限'], [60, 90, 120, 144, 0]],
    ['shake', '战斗屏幕微震'], ['fps', '显示帧率'], ['motion', '主菜单机库动画'],
  ];

  function syncOptions() {
    for (const b of document.querySelectorAll('[data-style]')) b.classList.toggle('active', draft.deluxe === (b.dataset.style === 'deluxe'));
    const qs = el('qualitySteps');
    if (qs) for (const b of qs.children) b.classList.toggle('active', draft.deluxe && +b.dataset.step === draft.quality);
    for (const [id, , values] of settings) {
      const input = el('v_' + id); if (!input) continue;
      if (values) input.value = draft[id]; else input.checked = draft[id];
      input.disabled = !draft.deluxe && !['motion', 'fps', 'shake'].includes(id);
    }
    const note = el('optNote');
    if (note) note.textContent = draft.deluxe
      ? '豪华 3D 画面（默认推荐）：程序化立体装甲 + HDR 泛光 + GPU 粒子；支持在下方微调画质档位与微震开关。'
      : '轻量 2D 矢量画面：极低 GPU 占用，保持与豪华模式完全一致的统一界面与 HUD。';
  }

  function openDlg(id) { if (game) game.clear(); const d = el(id); if (d && d.showModal) d.showModal(); }
  function options() {
    draft = { ...opt };
    const ready = gpu();
    const hw = el('hardware');
    if (hw) hw.textContent = ready ? ('WebGL 2 就绪  /  ' + adapter) : '当前浏览器未启用 WebGL 2，将自动使用 2D 矢量渲染。';
    syncOptions();
    openDlg('displayDialog');
  }

  function init(hooks) {
    game = hooks; stage = $q('.stage');
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY));
      if (saved && typeof saved.deluxe === 'boolean') Object.assign(opt, saved);
    } catch {}
    canvas = document.createElement('canvas'); canvas.id = 'vxGPU'; canvas.hidden = true;
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); lost = true; boot = false; canvas.hidden = true; in3D = false; if (game) game.resize(); });
    canvas.addEventListener('webglcontextrestored', () => { lost = false; failed = ''; cache.clear(); field = null; el('flatModel')?.remove(); gpu(); if (game) game.resize(); });
    const wrap = el('canvasWrap'); if (wrap) wrap.prepend(canvas);

    // 统一左侧配置 Tab（直接在静态结构上切换，零 DOM 搬迁）
    const tabBtns = [...document.querySelectorAll('.cfg-tabs button[data-tab]')];
    const tabPanes = [...document.querySelectorAll('.cfg-pane[data-pane]')];
    function selectTab(name) {
      tabBtns.forEach(b => b.classList.toggle('active', b.dataset.tab === name));
      tabPanes.forEach(p => p.classList.toggle('selected', p.dataset.pane === name));
    }
    tabBtns.forEach(b => { b.onclick = () => selectTab(b.dataset.tab); });
    if (tabBtns.length) selectTab(tabBtns[0].dataset.tab);

    const sc = el('shortcutV');
    if (sc) sc.addEventListener('click', e => { if (e.target.closest('button')) el('otherV')?.close(); }, true);

    if (el('vxHome')) el('vxHome').onclick = showHome;
    if (el('deploy')) el('deploy').onclick = enter;
    if (el('vxMore')) el('vxMore').onclick = () => openDlg('otherV');
    for (const b of document.querySelectorAll('[data-close]')) b.onclick = () => b.closest('dialog')?.close();
    for (const b of document.querySelectorAll('[data-gear]')) b.onclick = options;
    for (const b of document.querySelectorAll('[data-guide]')) b.onclick = () => openDlg('guideV');
    for (const b of document.querySelectorAll('[data-style]')) b.onclick = () => { draft.deluxe = b.dataset.style === 'deluxe'; syncOptions(); };

    const qs = el('qualitySteps');
    if (qs) {
      qs.replaceChildren();
      presets.forEach((text, i) => {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = text; b.dataset.step = i; qs.append(b);
        b.onclick = () => {
          draft.deluxe = true; draft.quality = i;
          for (const id of ['shadow', 'model', 'light', 'texture', 'fx']) draft[id] = i;
          draft.res = [.75, 1, 1.25, 1.5][i];
          syncOptions();
        };
      });
    }
    const cv = el('controlsV');
    if (cv) {
      cv.replaceChildren();
      for (const [id, text, values, keys] of settings) {
        const label = document.createElement('label'), input = document.createElement(values ? 'select' : 'input');
        input.id = 'v_' + id; label.textContent = text; label.append(input); cv.append(label);
        if (values) values.forEach((s, i) => input.add(new Option(s, keys ? keys[i] : i))); else input.type = 'checkbox';
        input.onchange = () => {
          draft[id] = values ? +input.value : input.checked;
          if (['shadow', 'model', 'light', 'texture', 'fx', 'res'].includes(id)) draft.quality = -1;
          syncOptions();
        };
      }
    }
    if (el('optReset')) el('optReset').onclick = () => { draft = { ...defaults }; syncOptions(); };
    if (el('optApply')) el('optApply').onclick = () => {
      opt = { ...draft };
      try { localStorage.setItem(STORAGE_KEY, JSON.stringify(opt)); } catch {}
      el('displayDialog')?.close();
      activate();
      if (menu) hero(performance.now());
    };
    if (el('heroNext')) el('heroNext').onclick = () => updateHero(1);
    if (el('heroBack')) el('heroBack').onclick = () => updateHero(-1);

    const hangar = el('hangar');
    if (hangar) {
      let drag = null;
      hangar.onpointerdown = e => { drag = e.clientX; hangar.setPointerCapture(e.pointerId); };
      hangar.onpointermove = e => { if (drag !== null) { heroAngle += (e.clientX - drag) * .012; drag = e.clientX; hero(performance.now()); } };
      hangar.onlostpointercapture = () => { drag = null; };
    }
    if (stage) new ResizeObserver(resizeStage).observe(stage);
    window.addEventListener('resize', () => { resizeStage(); if (menu) hero(performance.now()); });
    activate();
    measureRefresh();
    if (!location.search.includes('demo=1')) showHome();
  }

  /* 车型图鉴 3D 高精展台：复用主 WebGL2 上下文以 LOD=3 渲染任意角度与缩放（0.7×~2.8×），再拷贝到目标画布 */
  function renderInspect(targetCanvas, kitName, angle, zoom, gunOff) {
    if (!opt.deluxe || !targetCanvas || !gpu()) return false;
    const w = Math.max(120, targetCanvas.width || 560), h = Math.max(90, targetCanvas.height || 280);
    const prevW = canvas.width, prevH = canvas.height;
    resize(w, h);
    ensureTargets(w, h);
    if (!targets) { resize(prevW, prevH); return false; }
    const kit = PAL[kitName] ? kitName : '游骑';
    const kitIdx = KIT_IDX[kit] || 0;
    const base = PAL[kit] || [.61, .73, .79];
    const z = Math.max(.7, Math.min(2.8, Number(zoom) || 1));
    const scale = Math.min(w / 56, h / 32) * z;
    const a = (angle != null ? angle : 2.44);
    const models = new Set();
    add(models, 'hull', kit, 3, 0, 0, a, 1, base, 0, kitIdx, 0, 0, 0);
    add(models, 'gun', kit, 3, 0, 0, a + (gunOff != null ? gunOff : .24), 1, base, 0, kitIdx, 0, 0, 0);
    addSprites.length = smokeSprites.length = beamList.length = lightList.length = 0;
    const cp = [0, -h * .08 / scale, 2 * scale / w, -2 * scale / h];
    const flashArr = new Float32Array(MAXL * 3);
    drawWorld(cp, 1, 1, performance.now() * .001, true, models, null, flashArr, 2);
    const g2 = targetCanvas.getContext('2d');
    if (g2) { g2.clearRect(0, 0, w, h); g2.drawImage(canvas, 0, 0, w, h); }
    resize(prevW, prevH);
    ensureTargets(prevW, prevH);
    return true;
  }

  return {
    init, fx, battle, idle, renderInspect,
    perf: () => perf, targetFps, refresh: () => refreshHz,
    enterGame() { if (menu) enter(); },
    selectTab(name) { const b = document.querySelector('.cfg-tabs button[data-tab="' + name + '"]'); if (b) b.click(); },
    get active() { return in3D; },
    get menu() { return menu; },
    get config() { return opt; },
    blocked() { return menu || !!$q('.vx[open]'); },
    paint(now) { if (menu && opt.motion && now - menuPaint > 33 && !$q('.vx[open]')) { menuPaint = now; hero(now); } },
    ratio(d, cap) { return opt.deluxe ? Math.max(.6, Math.min(2.5, cap, d * opt.res)) : Math.min(d, cap); },
  };
})();
