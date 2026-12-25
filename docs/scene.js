// 1年分の指示を、光の粒の川として描く。サイトと動画で同じ場面を使う（WebGL 1、外部ライブラリなし）。
// 時刻 t（0〜30秒）だけで状態が決まる。サイトはスクロール量を、動画はコマの時刻を渡す。

export const DURATION = 30;
const L = 230,
  RING = 40,
  TAU = Math.PI * 2;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const smooth = (a, b, x) => {
  x = clamp((x - a) / (b - a));
  return x * x * x * (x * (x * 6 - 15) + 10);
};
const lerp = (a, b, k) => a + (b - a) * k;
const mix3 = (a, b, k) => [lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k)];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const add = (a, b, k = 1) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = a => {
  const n = Math.hypot(...a) || 1;
  return [a[0] / n, a[1] / n, a[2] / n];
};

// 川の中心。シェーダーの center() と同じ式
const center = u => [15 * Math.sin(6.1 * u + 0.4) + 6 * Math.sin(15 * u), 3.2 * Math.sin(9 * u), -L * (u - 0.5)];
const side = u => {
  const a = center(u - 0.002),
    b = center(u + 0.002);
  return unit([b[2] - a[2] ? -(b[2] - a[2]) : 0, 0, b[0] - a[0]]);
};
export const GLYPH_Z = L / 2 + 46;

// ---- 場面の進み方 -------------------------------------------------------
// 0-3秒 言葉の形 → 3-6秒 砕けて川になる → 6-14秒 川を下る → 14-17秒 30日より前が消える
// → 17-20秒 履歴から戻る → 20秒から 1年が輪になる
export function state(t) {
  return {
    glyph: 1 - smooth(2.7, 5.4, t),
    dust: smooth(14.3, 17.2, t) * (1 - smooth(17.7, 20, t)),
    ring: smooth(20.2, 23.2, t),
    clear: smooth(12.8, 14.8, t), // 振り返る場面から先は、遠くまで見通せるようにする
  };
}

function slerp(a, b, k) {
  const c = clamp(dot(a, b), -1, 1),
    o = Math.acos(c);
  if (o < 1e-3) return b;
  return unit(
    add(
      [
        (a[0] * Math.sin((1 - k) * o)) / Math.sin(o),
        (a[1] * Math.sin((1 - k) * o)) / Math.sin(o),
        (a[2] * Math.sin((1 - k) * o)) / Math.sin(o),
      ],
      b,
      Math.sin(k * o) / Math.sin(o),
    ),
  );
}

export function camera(t, aspect) {
  const tall = clamp((1.2 - aspect) / 0.7); // 縦長の画面では引いて、輪の全体を入れる
  const a = { eye: [2.5 * Math.sin(t * 0.5), 1.5 - t * 0.3, GLYPH_Z + lerp(29, 25, tall) - t * 1.8], at: [0, 0, GLYPH_Z] };
  const u = lerp(-0.05, 0.9, smooth(3.2, 15.4, t) * 0.35 + clamp((t - 3.2) / 12) * 0.65),
    sway = Math.sin(t * 0.8);
  const b = {
    eye: add(add(center(u), side(u), 1.5 * sway), [0, 5.2 - 1.6 * smooth(6, 10, t), 0]),
    at: add(center(u + 0.085), [0, 1.2, 0]),
  };
  const c = {
    eye: add(add(center(1.03), side(1.03), lerp(-9, -4, tall)), [0, lerp(20, 30, tall) + (t - 14) * 1.2, 0]),
    at: add(center(0.72), [0, lerp(-4, -14, tall), 0]),
  };
  const rise = smooth(20.5, 26.5, t),
    angle = 1.2 + (t - 20) * 0.11,
    far = lerp(lerp(74, 78, tall), lerp(92, 100, tall), rise),
    high = lerp(0.2, lerp(0.66, 0.95, tall), rise);
  const d = {
    eye: [Math.cos(angle) * far * Math.cos(high), far * Math.sin(high), Math.sin(angle) * far * Math.cos(high)],
    at: [0, lerp(0, -3, tall) * rise, 0],
  };
  let eye = a.eye,
    look = unit(sub(a.at, a.eye));
  for (const [cam, k] of [
    [b, smooth(3, 6, t)],
    [c, smooth(12.6, 15, t)],
    [d, smooth(19.6, 23.4, t)],
  ]) {
    eye = mix3(eye, cam.eye, k);
    look = slerp(look, unit(sub(cam.at, cam.eye)), k);
  }
  const bend = (center(u + 0.06)[0] - 2 * center(u + 0.03)[0] + center(u)[0]) * smooth(5, 7, t) * (1 - smooth(12.6, 14, t));
  const roll = clamp(bend * 0.16, -0.3, 0.3),
    right0 = unit(cross(look, [0, 1, 0])),
    up0 = cross(right0, look);
  const right = add([right0[0] * Math.cos(roll), right0[1] * Math.cos(roll), right0[2] * Math.cos(roll)], up0, Math.sin(roll));
  return { eye, look, right, up: cross(right, look), focal: lerp(1.35, 1.0, tall) };
}

// ---- 粒を作る -----------------------------------------------------------
function random(seed) {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let x = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x;
    return ((x ^ (x >>> 14)) >>> 0) / 4294967296;
  };
}
const COLORS = [
  [0.1, 0.62, 0.78],
  [1, 0.56, 0.06],
  [0.55, 0.42, 1],
  [1, 0.22, 0.42],
  [0.2, 0.55, 1],
  [0.16, 0.95, 0.5],
];

// weeks: [[週, 型ごとの件数...]]、glyph と digits は文字の形の点 [[x, y]...]（幅1の座標）
export function buildPoints(weeks, glyph, digits, count) {
  const rnd = random(20261224),
    rows = weeks.map(w => w.slice(1)),
    sums = rows.map(r => r.reduce((a, b) => a + b, 0)),
    top = Math.max(...sums);
  const width = Array.from({ length: 54 }, (_, i) => {
    const p = (i / 53) * (rows.length - 1),
      j = Math.min(rows.length - 2, Math.floor(p));
    return 1.3 + (6.2 * lerp(sums[j], sums[j + 1], p - j)) / top;
  });
  const total = sums.reduce((a, b) => a + b, 0),
    cumulative = [];
  let run = 0;
  for (const s of sums) cumulative.push((run += s / total));
  const gates = 12 * 520,
    numbers = digits.reduce((n, d) => n + Math.min(420, d.length), 0),
    stars = 2600,
    all = count + gates + numbers + stars;
  const A = new Float32Array(all * 4),
    B = new Float32Array(all * 4),
    G = new Float32Array(all * 3),
    C = new Float32Array(all * 3);
  let n = 0;
  const put = (a, g, c) => {
    A.set(a, n * 4);
    B.set([rnd(), rnd(), rnd(), rnd()], n * 4);
    G.set(g, n * 3);
    C.set(c, n * 3);
    n++;
  };
  for (let i = 0; i < count; i++) {
    const spark = i < Math.min(total, count * 0.04),
      pick = rnd(); // 明るい粒は、指示1件につき1つ
    const w = cumulative.findIndex(c => c >= pick),
      week = w < 0 ? rows.length - 1 : w,
      r = rows[week],
      s = sums[week] || 1;
    let left = rnd() * s,
      k = 0;
    while (k < r.length - 1 && left > r[k]) left -= r[k++];
    const before = r.slice(0, k).reduce((a, b) => a + b, 0),
      lane = ((before + rnd() * (r[k] || 1)) / s) * 2 - 1;
    const p = glyph[Math.floor(rnd() * glyph.length)],
      shade = k ? 1.5 : 0.55 + 0.5 * rnd();
    put(
      [(week + rnd()) / rows.length, lane, (rnd() + rnd() - 1) * (k ? 1.25 : 1), spark ? 1 : 0],
      [p[0] * 26 + (rnd() - 0.5) * 0.12, p[1] * 26 + (rnd() - 0.5) * 0.12, GLYPH_Z + (rnd() - 0.5) * 1.6],
      COLORS[k].map(v => v * shade),
    );
  }
  for (let m = 0; m < 12; m++) {
    const u = (m + 0.02) / 12;
    for (let i = 0; i < 520; i++) {
      const a = rnd() * TAU,
        r = 11 + (rnd() - 0.5) * 0.35;
      put([u, Math.cos(a) * r, Math.sin(a) * r, 2], [0, 0, 0], [0.55, 0.85, 0.9]);
    }
    for (let i = 0; i < Math.min(420, digits[m].length); i++) {
      const p = digits[m][i];
      put([u, p[0] * 5, p[1] * 5 + 14.5, 3], [0, 0, 0], [0.95, 1, 1]);
    }
  }
  while (n < all) {
    const z = rnd() * 2 - 1,
      a = rnd() * TAU,
      r = 260 + rnd() * 160,
      q = Math.sqrt(1 - z * z);
    put(
      [rnd(), 0, 0, 4],
      [Math.cos(a) * q * r, z * r, Math.sin(a) * q * r],
      [0.5, 0.75, 0.85].map(v => v * (0.3 + rnd())),
    );
  }
  return { A, B, G, C, count: n, width: new Float32Array(width) };
}

// ---- シェーダー ---------------------------------------------------------
const VERTEX = `
precision highp float;
attribute vec4 a; attribute vec4 b; attribute vec3 g; attribute vec3 c;
uniform float W[54]; uniform float T, glyph, dust, ring, clear, focal, scale, aspect; uniform vec3 eye, look, right, up;
varying vec3 color; varying float sharp;
const float TAU=6.2831853;
float ease(float x){x=clamp(x,0.,1.);return x*x*x*(x*(x*6.-15.)+10.);}
vec3 center(float u){return vec3(15.*sin(6.1*u+.4)+6.*sin(15.*u),3.2*sin(9.*u),-${L.toFixed(1)}*(u-.5));}
float width(float u){float p=clamp(u,0.,1.)*53.;int i=int(min(floor(p),52.));float x=0.,y=0.;for(int k=0;k<53;k++)if(k==i){x=W[k];y=W[k+1];}return mix(x,y,p-floor(p));}
void main(){
 float kind=a.w,u=a.x,life=1.,side_=a.y,high=a.z;
 if(kind<1.5){
  float run=fract(b.x+T*(.10+.10*b.y));u=clamp(u+(run-.5)*.022,0.,1.);life=sin(3.14159*run);
  float w=width(u);side_*=w;
  float wave=.55*sin(side_*.9+u*150.-T*2.2)+.35*sin(side_*1.7-u*230.-T*3.1+b.z*2.);
  high=high*(.35+.16*w)*(1.-.55*abs(a.y))+wave;
  if(kind>.5){high+=1.1+.8*sin(T*1.3+b.z*TAU);life=.55+.45*life;}
 }
 vec3 m=center(u),q=center(u+.002);vec3 lateral=normalize(vec3(-(q.z-m.z),0.,q.x-m.x));
 vec3 river=m+lateral*side_+vec3(0.,high,0.);
 float an=-TAU*u+TAU*.25;vec3 dir=vec3(cos(an),0.,sin(an));
 vec3 wheel=dir*(${RING.toFixed(1)}-side_*1.45)+vec3(0.,high*1.2,0.);
 if(kind>1.5&&kind<2.5)wheel=dir*(${RING.toFixed(1)}-side_*.55)+vec3(0.,high*.55,0.);
 vec3 face=vec3(0.);if(kind>2.5&&kind<3.5){face=(right*a.y+up*(a.z-14.5))*mix(1.,1.15,ring);river=m+vec3(0.,14.5,0.);wheel=dir*(${RING.toFixed(1)}+13.)+vec3(0.,2.,0.);}
 float rk=ease(ring*1.6-b.x*.6);
 vec3 lift=vec3(0.,sin(rk*3.14159)*(8.+16.*b.y),0.);
 vec3 p=mix(river,wheel,rk)+lift+face;
 float show=1.;
 if(kind<1.5){
  float gk=ease(1.-(1.-glyph)*1.7+b.x*.7);
  vec3 burst=normalize(vec3(b.y-.5,b.z-.5,b.w-.2))*sin(gk*3.14159)*(10.+22.*b.w);
  p=mix(p,g,gk)+burst;show=mix(1.,.62,gk);life=mix(life,1.,gk);
  if(gk>.98)p.xy+=.05*vec2(sin(T*3.+b.x*40.),cos(T*2.6+b.y*40.));
 }else if(kind<3.5)show=(1.-glyph)*(1.-glyph);
 if(kind<3.5){
  float old=step(u,.915),k=ease((dust*1.9-u*.9+b.z*.12-.05))*old*step(.001,dust);
  vec3 drift=vec3(sin(p.y*.31+b.x*9.+T*.7),1.1+b.y*1.6,cos(p.x*.27+b.w*9.+T*.6))*(5.+17.*b.w);
  p+=drift*k;show*=1.-.985*smoothstep(.1,.95,k);
  color=mix(c,vec3(1.5,.62,.2),k)*(1.+2.2*sin(k*3.14159));
 }else{p=g+eye*.9;color=c;life=.6+.4*sin(T*(.5+b.y)+b.x*40.);}
 vec3 d=p-eye;float z=dot(d,look);
 if(z<.4){gl_Position=vec4(2.,2.,2.,1.);gl_PointSize=1.;color=vec3(0.);sharp=0.;return;}
 gl_Position=vec4(dot(d,right)*focal/aspect/z,dot(d,up)*focal/z,0.,1.);
 float size=kind<.5?.052:kind<1.5?.15:kind<2.5?.06:kind<3.5?.085:.9;
 float blur=kind<3.5?.0075*abs(1.-min(z,60.)/22.)*smoothstep(26.,4.,z):0.;
 float px=(size/z*focal+blur)*scale,real=clamp(px,1.4,scale*.05);
 float energy=(size/z*focal*scale);energy=energy*energy/(real*real);
 float fog=kind<3.5?exp(-z/mix(mix(74.,190.,clear),420.,ring)):1.;
 color*=min(energy,1.6)*life*show*fog*(kind<.5?1.25:kind<1.5?3.2:kind<2.5?1.5:kind<3.5?3.:.55)*mix(1.,3.4,ring*(kind<1.5?1.:.15));
 gl_PointSize=real*2.6;sharp=px<2.?0.:1.;
}`;
const FRAGMENT = `precision mediump float;varying vec3 color;varying float sharp;
void main(){vec2 p=gl_PointCoord*2.-1.;float r=dot(p,p);if(r>1.)discard;gl_FragColor=vec4(color*exp(-r*3.4)*(1.-r),1.);}`;
const QUAD = `attribute vec2 a;varying vec2 v;void main(){v=a*.5+.5;gl_Position=vec4(a,0.,1.);}`;
const BLUR = `precision mediump float;varying vec2 v;uniform sampler2D s;uniform vec2 step_;
void main(){vec3 c=texture2D(s,v).rgb*.204;c+=(texture2D(s,v+step_*1.41).rgb+texture2D(s,v-step_*1.41).rgb)*.304;c+=(texture2D(s,v+step_*3.29).rgb+texture2D(s,v-step_*3.29).rgb)*.094;gl_FragColor=vec4(c,1.);}`;
const FINAL = `precision highp float;varying vec2 v;uniform sampler2D s,b0,b1,b2;uniform float gain,aspect,T;
void main(){vec2 q=(v-.5)*vec2(min(aspect,1.),1./max(aspect,1.));float r=dot(q,q);
 vec3 h=texture2D(s,v).rgb+texture2D(b0,v).rgb*.55+texture2D(b1,v).rgb*.6+texture2D(b2,v).rgb*.75;
 vec3 base=mix(vec3(.010,.045,.056),vec3(.002,.010,.014),smoothstep(0.,.55,r+abs(v.y-.45)*.35));
 vec3 c=vec3(1.)-exp(-(h*gain+base));c=mix(c,c*c*(3.-2.*c),.35)*(1.-.55*smoothstep(.12,.6,r));
 float n=fract(sin(dot(v*731.+T,vec2(12.9898,78.233)))*43758.5453);gl_FragColor=vec4(pow(c,vec3(.86))+(n-.5)*.012,1.);}`;

export function createScene(gl, points, { halfFloat = true } = {}) {
  const program = (v, f) => {
    const p = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, v],
      [gl.FRAGMENT_SHADER, f],
    ]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, source);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s) || 'shader');
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p) || 'link');
    const at = {};
    return { p, u: name => (at[name] ??= gl.getUniformLocation(p, name)), a: name => gl.getAttribLocation(p, name) };
  };
  const main = program(VERTEX, FRAGMENT),
    blur = program(QUAD, BLUR),
    final = program(QUAD, FINAL);
  const buffer = data => {
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    return b;
  };
  const sets = [
      ['a', 4, buffer(points.A)],
      ['b', 4, buffer(points.B)],
      ['g', 3, buffer(points.G)],
      ['c', 3, buffer(points.C)],
    ],
    quad = buffer(new Float32Array([-1, -1, 3, -1, -1, 3]));
  const half = halfFloat && gl.getExtension('OES_texture_half_float');
  if (half) {
    gl.getExtension('OES_texture_half_float_linear');
    gl.getExtension('EXT_color_buffer_half_float');
  }
  const full = !half && gl.getExtension('OES_texture_float');
  if (full) {
    gl.getExtension('OES_texture_float_linear');
    gl.getExtension('WEBGL_color_buffer_float');
  }
  let type = half ? half.HALF_FLOAT_OES : full ? gl.FLOAT : gl.UNSIGNED_BYTE,
    targets = null,
    size = '';
  const target = (w, h) => {
    const texture = gl.createTexture(),
      frame = gl.createFramebuffer();
    gl.bindTexture(gl.TEXTURE_2D, texture);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, type, null);
    for (const [k, v] of [
      [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
      [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
      [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
    ])
      gl.texParameteri(gl.TEXTURE_2D, k, v);
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
    return { texture, frame, w, h, ok: gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE };
  };
  const resize = (w, h) => {
    if (size === w + 'x' + h) return;
    size = w + 'x' + h;
    for (const t of targets || []) {
      gl.deleteTexture(t.texture);
      gl.deleteFramebuffer(t.frame);
    }
    const make = () => [
      target(w, h),
      ...[4, 4, 10, 10, 24, 24].map(k => target(Math.max(2, (w / k) | 0), Math.max(2, (h / k) | 0))),
    ];
    targets = make();
    if (!targets[0].ok && type !== gl.UNSIGNED_BYTE) {
      type = gl.UNSIGNED_BYTE;
      targets = make();
    }
  };
  const drawQuad = (p, to, textures) => {
    gl.bindFramebuffer(gl.FRAMEBUFFER, to ? to.frame : null);
    if (to) gl.viewport(0, 0, to.w, to.h);
    textures.forEach(([name, texture], i) => {
      gl.activeTexture(gl.TEXTURE0 + i);
      gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.uniform1i(p.u(name), i);
    });
    gl.bindBuffer(gl.ARRAY_BUFFER, quad);
    gl.enableVertexAttribArray(p.a('a'));
    gl.vertexAttribPointer(p.a('a'), 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
  // now は波とゆらぎの時刻。止まって見える場面でも水を動かすため、t と分ける
  return function render(t, w, h, { now = t, gain = 1, samples = 1, shutter = 0 } = {}) {
    resize(w, h);
    gl.disable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, targets[0].frame);
    gl.viewport(0, 0, w, h);
    gl.clearColor(0, 0, 0, 1);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.useProgram(main.p);
    gl.uniform1fv(main.u('W[0]'), points.width);
    for (const [name, n, b] of sets) {
      const at = main.a(name);
      gl.bindBuffer(gl.ARRAY_BUFFER, b);
      gl.enableVertexAttribArray(at);
      gl.vertexAttribPointer(at, n, gl.FLOAT, false, 0, 0);
    }
    const aspect = w / h;
    for (let i = 0; i < samples; i++) {
      const d = samples > 1 ? (i / (samples - 1) - 0.5) * shutter : 0,
        s = state(t + d),
        cam = camera(t + d, aspect),
        f = cam.focal * (aspect < 1 ? aspect * 1.25 : 1);
      for (const k of ['glyph', 'dust', 'ring', 'clear']) gl.uniform1f(main.u(k), s[k]);
      for (const k of ['eye', 'look', 'right', 'up']) gl.uniform3fv(main.u(k), cam[k]);
      gl.uniform1f(main.u('T'), now + d);
      gl.uniform1f(main.u('focal'), f);
      gl.uniform1f(main.u('scale'), h / 2);
      gl.uniform1f(main.u('aspect'), aspect);
      gl.drawArrays(gl.POINTS, 0, points.count);
    }
    for (const [name] of sets) gl.disableVertexAttribArray(main.a(name));
    gl.disable(gl.BLEND);
    gl.useProgram(blur.p);
    let from = targets[0];
    for (const i of [1, 3, 5]) {
      for (const [to, x, y] of [
        [targets[i + 1], 1, 0],
        [targets[i], 0, 1],
      ]) {
        gl.uniform2f(blur.u('step_'), x / to.w, y / to.h);
        drawQuad(blur, to, [['s', from.texture]]);
        from = to;
      }
    }
    gl.useProgram(final.p);
    gl.uniform1f(final.u('gain'), gain / samples);
    gl.uniform1f(final.u('aspect'), aspect);
    gl.uniform1f(final.u('T'), now % 7);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    gl.viewport(0, 0, w, h);
    drawQuad(final, null, [
      ['s', targets[0].texture],
      ['b0', targets[1].texture],
      ['b1', targets[3].texture],
      ['b2', targets[5].texture],
    ]);
  };
}
