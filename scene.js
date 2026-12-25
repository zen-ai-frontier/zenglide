"use strict";
/* The field of tiles and the glider above it. Plain WebGL, so nothing has to be downloaded for it. */
window.makeScene = (canvas, { slot, skyline = .4, eye = 3.1, floor = true } = {}) => {
  const gl = canvas.getContext("webgl", { antialias: true, alpha: true, premultipliedAlpha: true, powerPreference: "low-power" });
  const none = { off: true, draw() {}, ripple() {}, spin() {} };
  if (!gl) { canvas.remove(); return none; }

  const LIGHT = `
vec3 aurora(float k){vec3 a=vec3(.53,.98,.8),b=vec3(.62,.57,1.),c=vec3(1.,.62,.85);k=clamp(k,0.,1.);return k<.5?mix(a,b,k*2.):mix(b,c,k*2.-1.);}`;
  const FIELD_V = `attribute vec3 p;attribute vec2 c;attribute vec4 n;uniform mat4 m;uniform float t,lift,slide,gone;uniform vec2 hand;uniform vec3 ring[4];
varying vec3 N;varying float E,H,Z,X,G;
void main(){
  float y=c.y-gone;vec2 e=vec2(c.x,c.y+slide);
  float wave=.5+.26*sin(c.x*.55+t*.5)+.22*sin(y*.5-t*.38+c.x*.2)+.16*sin(c.x*1.3+y*.9+t*.3);
  float d=distance(e,hand),glow=lift*exp(-d*d*.42),h=wave*.55+glow*.62;
  for(int i=0;i<4;i++){float age=t-ring[i].z,far=distance(e,ring[i].xy)-age*7.;if(age<3.)glow+=exp(-far*far*1.6)*(1.-age/3.)*.9;}
  h+=glow*.3;
  vec3 q=vec3(p.x+e.x,p.y>.5?h:-1.2,p.z+e.y);
  N=n.xyz;E=n.w;H=p.y>.5?1.:0.;Z=-e.y;X=c.x-y*.4;G=glow+wave*.12;
  gl_Position=m*vec4(q,1.);
}`;
  const FIELD_F = `precision highp float;varying vec3 N;varying float E,H,Z,X,G;uniform float t,near,far,dawn;` + LIGHT + `
void main(){
  float snow=clamp(dawn*2.4-Z/far,0.,1.),top=step(.5,N.y);
  vec3 hue=aurora(.5+.5*sin(X*.16+Z*.09+t*.12));
  vec3 night=mix(vec3(.03,.075,.17),vec3(.07,.15,.31),top)+hue*(.05+.55*G)*mix(.35*H,1.,top);
  float rim=top*smoothstep(.84,.97,E);
  night+=hue*rim*(.32+1.2*G);
  vec3 day=mix(vec3(.70,.78,.89)+.1*H,vec3(.925,.955,.98),top)-rim*vec3(.07,.05,.02)+hue*G*.08;
  day=mix(day,vec3(.918,.949,.973),smoothstep(.55,.95,dawn));
  vec3 k=mix(night,day,snow);
  float a=1.-smoothstep(far*.42,far*.93,Z);
  gl_FragColor=vec4(k*a,a);
}`;
  const GLIDER_V = `attribute vec3 p;attribute vec3 n;attribute vec2 k;uniform mat4 m,r;varying vec3 N,P;varying vec2 K;void main(){N=(r*vec4(n,0.)).xyz;P=(r*vec4(p,1.)).xyz;K=k;gl_Position=m*vec4(p,1.);}`;
  const GLIDER_F = `precision highp float;varying vec3 N,P;varying vec2 K;uniform float t,fade;` + LIGHT + `
vec3 around(vec3 d){float b=d.y*1.2+.35*sin(d.x*2.6+t*.4)+.12*sin(d.x*6.-t*.6);
  return vec3(.03,.06,.15)+aurora(.5+d.x*.5-d.y*.25)*(smoothstep(-.1,.45,b)*(1.-smoothstep(.45,1.25,b)))*1.05;}
void main(){
  vec3 n=normalize(N),v=normalize(vec3(0.,0.,5.)-P);if(dot(n,v)<0.)n=-n;
  vec3 r=reflect(-v,n);float f=pow(1.-max(dot(n,v),0.),3.),s=pow(max(dot(r,normalize(vec3(-.35,.8,.6))),0.),42.);
  vec3 dark=vec3(.035,.035,.075)+around(r)*(.5+.8*f)+s*.55;
  vec3 edge=aurora(K.y)*(.42+.62*max(dot(n,normalize(vec3(-.3,.8,.7))),0.))+around(r)*.16+s*.7;
  gl_FragColor=vec4(mix(dark,edge,K.x)*fade,fade);
}`;
  const program = (v, f) => {
    const p = gl.createProgram();
    for (const [kind, code] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const s = gl.createShader(kind); gl.shaderSource(s, code); gl.compileShader(s); gl.attachShader(p, s); }
    gl.linkProgram(p);
    return gl.getProgramParameter(p, gl.LINK_STATUS) ? p : null;
  };
  const A = program(FIELD_V, FIELD_F), B = program(GLIDER_V, GLIDER_F);
  if (!A || !B) { canvas.remove(); return none; }
  const of = (p, ...names) => Object.fromEntries(names.map(n => [n, gl.getUniformLocation(p, n)]));
  const ua = of(A, "m", "t", "lift", "hand", "ring", "near", "far", "slide", "gone", "dawn"), ub = of(B, "m", "r", "t", "fade");

  /* Matrices, column by column. */
  const mul = (a, b) => { const o = new Float32Array(16); for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) o[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k]; return o; };
  const lens = (f, wide, n, z) => new Float32Array([f / wide, 0, 0, 0, 0, f, 0, 0, 0, 0, (z + n) / (n - z), -1, 0, 0, 2 * z * n / (n - z), 0]);
  const move = (x, y, z) => new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, x, y, z, 1]);
  const turn = (axis, a) => { const c = Math.cos(a), s = Math.sin(a); return new Float32Array(axis === "x" ? [1, 0, 0, 0, 0, c, s, 0, 0, -s, c, 0, 0, 0, 0, 1] : axis === "y" ? [c, 0, -s, 0, 0, 1, 0, 0, s, 0, c, 0, 0, 0, 0, 1] : [c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]); };

  /* ---- The tiles. The camera stands above them and looks a little down. */
  const F = 1.6, EYE = eye, FAR = 32, tilt = Math.atan((1 - 2 * skyline) / F);
  const NEAR = EYE / Math.tan(tilt + Math.atan(1 / F));
  const tiles = gl.createBuffer();
  let count = 0, made = 0;
  function lay(wide) {
    const out = [], R = .5, gap = .955, corner = i => [Math.sin(i * Math.PI / 3), Math.cos(i * Math.PI / 3)];
    const put = (x, y, z, cx, cz, nx, ny, nz, e) => out.push(x, y, z, cx, cz, nx, ny, nz, e);
    for (let row = 0, z = NEAR - 1.4; z < FAR; row++, z += R * 1.5) {
      const half = Math.ceil((Math.max(z, NEAR) * 1.15 * wide / F + 1.2) / (R * Math.sqrt(3)));
      for (let i = -half; i <= half; i++) {
        const cx = (i + (row % 2 ? .5 : 0)) * R * Math.sqrt(3), cz = -z;
        for (let k = 0; k < 6; k++) {
          const [ax, az] = corner(k), [bx, bz] = corner(k + 1), r = R * gap;
          put(0, 1, 0, cx, cz, 0, 1, 0, 0); put(ax * r, 1, az * r, cx, cz, 0, 1, 0, 1); put(bx * r, 1, bz * r, cx, cz, 0, 1, 0, 1);
          const nx = (ax + bx) / 1.732, nz = (az + bz) / 1.732;
          if (nz < -.1) continue;                          // The far sides are never seen.
          for (const [x, y, zz] of [[ax, 1, az], [ax, 0, az], [bx, 1, bz], [bx, 1, bz], [ax, 0, az], [bx, 0, bz]]) put(x * r, y, zz * r, cx, cz, nx, 0, nz, 0);
        }
      }
    }
    gl.bindBuffer(gl.ARRAY_BUFFER, tiles);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW);
    count = out.length / 9;
    made = wide;
  }

  /* ---- The glider: the same outline as the logo, with a rounded rim and a fold along the middle. */
  const shape = (() => {
    const pts = [[7.8, 6.8], [16.9, 28], [18.8, 17.8], [29, 15.9]].map(([x, y]) => [(x - 17.2) / 11, -(y - 16.2) / 11]);
    const fold = [.02, -.05, .24, -.05], R = .17, ARC = 7, UP = 8, out = [], rings = [];
    const hue = (x, y) => Math.min(1, Math.max(0, .5 + (x - y) * .42));
    const add = (q, n, rim) => out.push(...q, ...n, rim, hue(q[0], q[1]));
    const dirs = pts.map((p, i) => { const q = pts[(i + 1) % 4], dx = q[0] - p[0], dy = q[1] - p[1], l = Math.hypot(dx, dy); return [-dy / l * -1, dx / l * -1]; });
    const area = pts.reduce((s, p, i) => { const q = pts[(i + 1) % 4]; return s + p[0] * q[1] - q[0] * p[1]; }, 0), sign = area > 0 ? 1 : -1;
    const normal = i => { const [x, y] = dirs[(i + 4) % 4]; return [x * sign, y * sign]; };
    for (let u = -UP; u <= UP; u++) {
      const th = u / UP * Math.PI / 2, rad = R * Math.cos(th), ring = [];
      pts.forEach((p, i) => {
        const a = normal(i - 1), b = normal(i), turnAt = a[0] * b[1] - a[1] * b[0];
        let from = Math.atan2(a[1], a[0]), by = Math.atan2(b[1], b[0]) - from;
        while (by > Math.PI) by -= 2 * Math.PI; while (by < -Math.PI) by += 2 * Math.PI;
        for (let k = 0; k <= ARC; k++) {
          let nx, ny, l = 1;
          if (turnAt * sign > 0) { const w = from + by * k / ARC; nx = Math.cos(w); ny = Math.sin(w); }
          else { nx = a[0] + b[0]; ny = a[1] + b[1]; const h = Math.hypot(nx, ny); nx /= h; ny /= h; l = 1 / Math.max(.45, nx * a[0] + ny * a[1]); }
          ring.push([[p[0] + nx * rad * l, p[1] + ny * rad * l, R * .62 * Math.sin(th) + fold[i] * Math.sin(th)], [nx * Math.cos(th), ny * Math.cos(th), Math.sin(th)]]);
        }
      });
      rings.push(ring);
    }
    for (let u = 0; u < rings.length - 1; u++) for (let k = 0, n = rings[u].length; k < n; k++) {
      const a = rings[u][k], b = rings[u][(k + 1) % n], c = rings[u + 1][k], d = rings[u + 1][(k + 1) % n];
      for (const q of [a, b, c, c, b, d]) add(q[0], q[1], 1);
    }
    for (const side of [1, -1]) for (const tri of [[0, 1, 2], [0, 2, 3]]) {
      const q = tri.map(i => [pts[i][0], pts[i][1], side * (R * .62 + fold[i] + .004)]), e = q[1].map((v, i) => v - q[0][i]), f = q[2].map((v, i) => v - q[0][i]);
      let n = [e[1] * f[2] - e[2] * f[1], e[2] * f[0] - e[0] * f[2], e[0] * f[1] - e[1] * f[0]];
      const l = Math.hypot(...n) * Math.sign(n[2] * side || 1);
      n = n.map(v => v / l);
      for (const x of q) add(x, n, 0);
    }
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW);
    return { b, n: out.length / 8 };
  })();

  const use = (p, buffer, size, parts) => {
    gl.useProgram(p);
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    for (let i = 0; i < 3; i++) gl.disableVertexAttribArray(i);
    let at = 0;
    for (const [name, n] of parts) { const l = gl.getAttribLocation(p, name); if (l >= 0) { gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, n, gl.FLOAT, false, size * 4, at * 4); } at += n; }
  };
  const rings = new Float32Array(12).fill(-99);
  let next = 0, now = 0, hand = [0, -9], goal = [0, -9], lift = 0, over = 0, look = [0, 0], wish = [0, 0], whirl = 0, dead = false, slow = 0, sharp = Math.min(devicePixelRatio || 1, 1.6);

  /** Where on the field a point of the window is. */
  function ground(x, y) {
    const b = canvas.getBoundingClientRect(), wide = b.width / b.height;
    const nx = (x - b.left) / b.width * 2 - 1, down = tilt + Math.atan(-(1 - (y - b.top) / b.height * 2) / F);
    if (down < .1) return null;
    const flat = EYE / Math.tan(down), slant = Math.hypot(EYE, flat) * Math.cos(down - tilt);
    return [nx * wide / F * slant, -flat];
  }
  addEventListener("pointermove", e => {
    const g = ground(e.clientX, e.clientY);
    over = g && e.pointerType !== "touch" ? 1 : 0;
    if (g) goal = g;
    wish = [e.clientX / innerWidth * 2 - 1, e.clientY / innerHeight * 2 - 1];
  }, { passive: true });
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); dead = true; canvas.remove(); });

  return {
    ripple(x, y) { const g = ground(x, y) || [0, -8]; rings.set([g[0], g[1], now], next * 3); next = (next + 1) % 4; },
    spin() { whirl = 1; },
    draw(time, gap, still, { go = 0, dawn = 0, ghosts = null } = {}) {
      if (dead) return;
      now = time;
      slow = slow * .95 + gap * .05;
      if (slow > .03 && sharp > .7) { sharp *= .8; slow = .016; }
      const box = canvas.getBoundingClientRect(), scale = Math.min(sharp, Math.sqrt(2.6e6 / Math.max(1, box.width * box.height)));
      const w = Math.max(1, Math.round(box.width * scale)), h = Math.max(1, Math.round(box.height * scale)), wide = w / h;
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      if (!count || wide > made || wide < made * .6) lay(Math.min(2.6, wide * 1.1));
      const ease = 1 - Math.exp(-gap * 7);
      for (let i = 0; i < 2; i++) { hand[i] += (goal[i] - hand[i]) * ease; look[i] += (wish[i] - look[i]) * ease * .6; }
      lift += (over - lift) * ease * .6;
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      if (floor) {
      use(A, tiles, 9, [["p", 3], ["c", 2], ["n", 4]]);
      gl.uniformMatrix4fv(ua.m, false, mul(lens(F, wide, .3, 60), mul(turn("x", tilt), move(0, -EYE, 0))));
      gl.uniform1f(ua.t, time); gl.uniform1f(ua.lift, lift); gl.uniform2f(ua.hand, hand[0], hand[1]); gl.uniform3fv(ua.ring, rings); gl.uniform1f(ua.near, NEAR); gl.uniform1f(ua.far, FAR);
      gl.uniform1f(ua.slide, go % 1.5); gl.uniform1f(ua.gone, go - go % 1.5); gl.uniform1f(ua.dawn, dawn);
      gl.drawArrays(gl.TRIANGLES, 0, count);
      }

      if (ghosts) {                              // Many faint gliders along its way are the blur of something fast.
        use(B, shape.b, 8, [["p", 3], ["n", 3], ["k", 2]]);
        gl.uniform1f(ub.t, time);
        for (const g of ghosts) {
          const side = g.size * scale, r = mul(turn("y", g.bank), mul(turn("x", g.dip), turn("z", g.roll || 0)));
          gl.viewport(Math.round(g.x * scale - side / 2), Math.round(h - g.y * scale - side / 2), Math.round(side), Math.round(side));
          gl.clear(gl.DEPTH_BUFFER_BIT);
          gl.uniformMatrix4fv(ub.m, false, mul(lens(2.55, 1, .5, 20), mul(move(0, 0, -5), r))); gl.uniformMatrix4fv(ub.r, false, r); gl.uniform1f(ub.fade, g.fade);
          gl.drawArrays(gl.TRIANGLES, 0, shape.n);
        }
      }
      if (!slot) return;
      const s = slot.getBoundingClientRect(), side = Math.min(s.width, s.height) * 1.5 * scale;
      if (side > 20) {
        whirl = Math.max(0, whirl - gap / 1.3);
        const roll = (1 - Math.pow(1 - whirl, 3)) * -Math.PI * 2, float = still ? 0 : Math.sin(time * .9);
        gl.viewport(Math.round((s.left + s.width / 2 - box.left) * scale - side / 2), Math.round(h - (s.top + s.height / 2 - box.top) * scale - side / 2 + float * side * .018), Math.round(side), Math.round(side));
        gl.clear(gl.DEPTH_BUFFER_BIT);
        const r = mul(turn("y", .42 + look[0] * .5 + (still ? 0 : Math.sin(time * .5) * .1) + roll), mul(turn("x", -.42 + look[1] * .32 + scrollY / innerHeight * .5), turn("z", .06 + float * .03)));
        use(B, shape.b, 8, [["p", 3], ["n", 3], ["k", 2]]);
        gl.uniformMatrix4fv(ub.m, false, mul(lens(2.55, 1, .5, 20), mul(move(0, 0, -5), r))); gl.uniformMatrix4fv(ub.r, false, r); gl.uniform1f(ub.t, time); gl.uniform1f(ub.fade, 1);
        gl.drawArrays(gl.TRIANGLES, 0, shape.n);
      }
    },
  };
};
window.scene = makeScene(document.getElementById("field"), { slot: document.getElementById("slot") });
