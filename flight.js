"use strict";
/* The page stands still while you scroll, and the glider flies through four jobs. Everything depends only on how far you scrolled, so it runs backwards too. */
(() => {
  const root = document.getElementById("flight"), stage = document.getElementById("stage"), space = document.getElementById("space"), lines = [...document.getElementById("lines").children];
  const still = matchMedia("(prefers-reduced-motion:reduce)");
  const el = (kind, ...inside) => { const [tag, ...names] = kind.split("."), e = document.createElement(tag || "div"); e.className = names.join(" "); e.append(...inside); return e; };
  const pic = (name, kind) => { const p = el("img." + kind); p.src = `files/${name}.webp`; p.alt = ""; p.decoding = "async"; return p; };
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), part = (v, a, b) => clamp((v - a) / (b - a)), soft = v => v * v * (3 - 2 * v), out = v => 1 - Math.pow(1 - v, 4);
  const between = (a, b, k) => a + (b - a) * k;

  /* ---- The four windows. Each gives what to press, when, and what happens after. */
  const shell = (title, ...inside) => el("div.pane", el("p.top", title), ...inside);

  const names = ["Running shoes, half price", "Best trainers this year", "Are blue shoes in?", "Why did Rome fall?", "Shoe size chart", "How leaves work", "Sneaker cleaning tips", "Exam timetable", "Shoes like yours"], kept = { 3: "rome", 5: "leaf", 7: "hours" };
  let shoe = 0;
  const cards = names.map((n, i) => {
    const face = el("i.shot");
    if (kept[i]) face.style.backgroundImage = `url(files/${kept[i]}.webp)`;
    else { face.classList.add("shoe"); face.style.backgroundPosition = `${shoe % 3 * 50}% ${Math.floor(shoe / 3) * 100}%`; shoe++; }
    return el("div.tabcard" + (kept[i] ? "" : ".shut"), face, el("span", n));
  });
  const tabs = shell("9 tabs", el("div.wall", ...cards));

  const papers = ["Invoice March", "Invoice April", "Invoice May", "Invoice June"].map((n, i) => el("div.sheet2", el("b", n), el("i"), el("i"), el("i.short"), el("em", ["$120", "$85", "$240", "$96"][i])));
  const folder = el("div.folder", el("b", "Invoices"), el("span", "Empty"));
  const files = shell("Downloads", el("div.pile", ...papers), folder);

  const pickles = el("span.tick2", "Pickles"), buy = el("span.buy", "Add to basket"), ask = el("div.wants", el("b", "Pay $7 to Corner Kitchen?"), el("p", "It waits for you here."), el("div", el("span", "No"), el("span", "Allow")));
  const food = shell("Corner Kitchen", el("div.dish2", pic("shawarma", "big"), el("div", el("h4", "Chicken shawarma"), el("p", "$7"), el("div.ticks2", el("span.tick2", "Garlic sauce"), pickles, el("span.tick2", "Chips")), buy)), ask);

  const said = "Rome grew too big to defend and too expensive to run. Emperors raised taxes to pay the army, and trade slowed. New rulers kept fighting each other for the throne.".split(" ").map(w => el("span", w + " "));
  const clip = el("div.clip2", pic("rome", "thumb2"), el("span", el("b", "History sheet"), "1 page")), doc = el("div.essay", el("h4", "Why did Rome fall?"), el("p", ...said));
  const essay = shell("Classroom", el("div.desk2", clip, doc));

  const JOBS = [
    { pane: tabs, at: [0, 0, 0, -10], press: [[() => cards[0], .36]], show: u => cards.forEach((c, i) => {
      if (kept[i]) return;
      const k = out(part(u, .38 + i * .012, .56 + i * .012)), x = i % 3 - 1, y = Math.floor(i / 3) - 1;
      c.style.transform = `translate3d(${x * 260 * k + 60 * k}px,${(y * 200 - 160) * k}px,${520 * k}px) rotate3d(${y + .4},${x + .3},.4,${k * 110}deg)`;
      c.style.opacity = 1 - part(k, .55, 1);
    }) },
    { pane: files, at: [1150, -90, -420, 16], press: [[() => papers[1], .34], [() => folder, .46]], show: u => {
      const f = folder.offsetLeft + folder.offsetWidth / 2, g = folder.offsetTop + folder.offsetHeight / 2;
      papers.forEach((p, i) => {
        const k = soft(part(u, .455 + i * .025, .56 + i * .025)), x = f - p.parentNode.offsetLeft - p.offsetLeft - p.offsetWidth / 2, y = g - p.parentNode.offsetTop - p.offsetTop - p.offsetHeight / 2;
        p.classList.toggle("picked", u > .345);
        p.style.transform = `translate3d(${x * k}px,${y * k - Math.sin(k * Math.PI) * 90}px,${Math.sin(k * Math.PI) * 220 + 8}px) rotateZ(${(i - 1.5) * 8 * Math.sin(k * Math.PI)}deg) scale(${1 - k * .72})`;
        p.style.opacity = 1 - part(k, .9, 1);
      });
      const n = Math.round(part(u, .56, .635) * 4);
      folder.lastChild.textContent = n ? n + (n > 1 ? " files" : " file") : "Empty";
      folder.classList.toggle("full", n > 0);
    } },
    { pane: food, at: [2250, 60, 60, -14], press: [[() => pickles, .34], [() => buy, .45]], show: u => {
      pickles.classList.toggle("off", u > .345);
      buy.classList.toggle("done", u > .455);
      buy.textContent = u > .455 ? "Added" : "Add to basket";
      const k = out(part(u, .5, .64));
      ask.style.opacity = k;
      ask.style.transform = `translate3d(0,${(1 - k) * 60}px,${150 * k}px) rotateX(${(1 - k) * -50}deg)`;
    } },
    { pane: essay, at: [3400, -60, -300, 13], press: [[() => clip, .33], [() => doc.firstChild, .46]], show: u => {
      const k = soft(part(u, .33, .4)) * (1 - soft(part(u, .42, .47)));
      clip.style.transform = `translateZ(${20 + 190 * k}px) scale(${1 + .25 * k})`;
      const n = part(u, .47, .74) * said.length;
      said.forEach((w, i) => { w.style.opacity = clamp(n - i); });
    } },
  ];
  const holds = JOBS.map((j, i) => { const h = el("div.hold", j.pane); h.style.transform = `translate(-50%,-50%) translate3d(calc(var(--u)*${j.at[0]}),calc(var(--u)*${j.at[1]}),calc(var(--u)*${j.at[2]})) rotateY(${j.at[3]}deg) scale3d(var(--k),var(--k),var(--k))`; space.append(h); return h; });
  const world = space;

  if (still.matches || !window.makeScene) { root.classList.add("still"); JOBS.forEach(j => j.show(1)); return; }
  // The ground lies behind the windows and the glider flies in front of them.
  const scene = makeScene(document.getElementById("ground"), { skyline: .56, eye: 2.3 }), air = makeScene(document.getElementById("flyer"), { floor: false });

  /* Where the glider has to be, and when. Between two places it needs hardly any scrolling, so it always darts. */
  const stops = [{ t: 0, at: [.5, .34] }];
  JOBS.forEach((j, i) => { j.press.forEach(([thing, t]) => stops.push({ t: i + t, thing })); stops.push({ t: i + .72, at: [i % 2 ? .2 : .84, .2] }); });
  stops.push({ t: 4.5, at: [.5, .3] });
  const DASH = .075, clicks = stops.filter(s => s.thing);

  let wide = 1, high = 1, now = -1, before = -1, trail = [], live = false, last = 0;
  /* The windows take the room the words leave, on any screen: beside them, or below them on a narrow one. */
  const measure = () => {
    wide = stage.clientWidth; high = stage.clientHeight;
    const stacked = matchMedia("(max-width:820px)").matches && wide < high * 1.25, edge = Math.max(20, wide / 2 - 590);
    const from = stacked ? 0 : edge + Math.min(368, wide * .3) + 24, room = wide - from - (stacked ? 0 : Math.max(16, edge * .5));
    const k = clamp(Math.min(room / 710, high * (stacked ? .42 : .6) / 430), .3, 1.15);
    root.classList.toggle("stacked", stacked);
    stage.style.setProperty("--k", k); stage.style.setProperty("--u", k + "px");
    space.style.left = from + room / 2 + "px"; space.style.top = stacked ? "56%" : "47%";
  };
  const spot = s => {
    if (s.at) return [s.at[0] * wide, s.at[1] * high];
    const b = s.thing().getBoundingClientRect(), o = stage.getBoundingClientRect();
    return [b.left - o.left + b.width * .5, b.top - o.top + b.height * .5];
  };
  function where(t) {
    let i = 0;
    while (i < stops.length - 1 && t >= stops[i + 1].t) i++;
    const a = spot(stops[i]), next = stops[i + 1];
    if (!next || t < next.t - DASH) return a;
    const b = spot(next), k = soft(part(t, next.t - DASH, next.t - .008)), lift = Math.min(150, Math.hypot(b[0] - a[0], b[1] - a[1]) * .22) * Math.sin(k * Math.PI);
    return [between(a[0], b[0], k), between(a[1], b[1], k) - lift];
  }
  function ring(x, y) {
    for (let i = 0; i < 2; i++) {
      const r = el("i.ring");
      r.style.left = x + "px"; r.style.top = y + "px";
      stage.append(r);
      r.animate([{ scale: .1, opacity: 1 }, { scale: 1 + i * .6, opacity: 0 }], { duration: 520 + i * 160, delay: i * 60, easing: "cubic-bezier(.1,.7,.3,1)", fill: "both" }).finished.then(() => r.remove(), () => r.remove());
    }
  }

  function camera(t) {
    const i = Math.min(3, Math.floor(t)), k = i ? soft(part(t, i, i + .26)) : 1, a = JOBS[Math.max(0, i - 1)].at, b = JOBS[i].at, back = soft(part(t, 3.95, 4.45));
    let x = between(a[0], b[0], k), y = between(a[1], b[1], k), z = between(a[2], b[2], k), r = between(a[3], b[3], k) * .72;
    const swoop = Math.sin(k * Math.PI) * (i ? 520 : 0);
    x = between(x, 1700, back); y = between(y, -10, back); z = between(z - swoop * 0, 0, back) + swoop + 3300 * back; r = r * (1 - back);
    world.style.transform = `rotateY(${-r}deg) translate3d(calc(var(--u)*${-x}),calc(var(--u)*${-y}),calc(var(--u)*${-z}))`;
  }

  function frame(ms) {
    if (!live) return;
    const time = ms / 1000, gap = Math.min(.05, time - last || .016);
    last = time;
    const r = root.getBoundingClientRect(), goal = clamp(-r.top / Math.max(1, r.height - high)) * 5;
    if (now < 0) now = before = goal;
    now += (goal - now) * (1 - Math.exp(-gap * 11));
    camera(now);
    JOBS.forEach((j, i) => {
      const u = now - i, seen = u > -.75 && u < 1.3 || now > 3.8;
      holds[i].style.visibility = seen ? "visible" : "hidden";
      if (seen) j.show(u);
    });
    lines.forEach((l, i) => { const u = now - i, k = Math.min(i ? part(u, .26, .34) : 1, i === 4 ? 1 - part(u, .55, .75) : 1 - part(u, .84, .96)); l.style.opacity = k; l.style.transform = `translateY(${(1 - k) * (u < .5 ? 34 : -34)}px)`; });
    for (const c of clicks) if (before < c.t && now >= c.t) { const p = spot(c); ring(...p); const o = stage.getBoundingClientRect(); scene.ripple(p[0] + o.left, o.top + high * .86); }
    before = now;

    const p = where(now), was = trail[0] || p, vx = (p[0] - was[0]) / gap, vy = (p[1] - was[1]) / gap, fast = Math.hypot(vx, vy);
    trail = [p, ...trail].slice(0, 4);
    const size = clamp(wide * .16, 120, 210), tip = size * .2, dawn = part(now, 4.5, 4.95), ghosts = [];
    const gone = 1 - part(now, 4.55, 4.8), bank = clamp(vx / 3800, -1, 1) + .18, dip = clamp(vy / 3800, -.8, .8) - .16;
    const way = trail.slice(0, 3), reach = way.reduce((s, q, i) => i ? s + Math.hypot(q[0] - way[i - 1][0], q[1] - way[i - 1][1]) : 0, 0), n = clamp(Math.round(reach / 9), 0, 22);
    for (let i = n; i > 0; i--) {
      const k = i / (n + 1) * (way.length - 1), a = way[Math.floor(k)], b = way[Math.min(way.length - 1, Math.floor(k) + 1)], f = k % 1;
      ghosts.push({ x: between(a[0], b[0], f) + tip, y: between(a[1], b[1], f) + tip, size, bank, dip, fade: .2 * (1 - i / (n + 1)) * gone });
    }
    const hover = Math.sin(time * 2.2) * 3 * (fast < 60);
    ghosts.push({ x: p[0] + tip, y: p[1] + tip + hover, size, bank, dip, roll: Math.sin(time) * .04 + (now > 4 ? soft(part(now, 4.05, 4.45)) * Math.PI * 2 : 0), fade: gone * (n > 6 ? .72 : 1) });
    scene.draw(time, gap, false, { go: now * 9 + time * .25, dawn });
    air.draw(time, gap, false, { ghosts });
    stage.style.setProperty("--dawn", dawn);
    requestAnimationFrame(frame);
  }
  measure();
  addEventListener("resize", measure);
  new IntersectionObserver(([e]) => {
    const on = e.isIntersecting && !document.hidden;
    if (on && !live) { live = true; last = 0; measure(); requestAnimationFrame(frame); }
    live = on;
  }).observe(root);
  document.addEventListener("visibilitychange", () => { const r = root.getBoundingClientRect(), on = !document.hidden && r.top < innerHeight && r.bottom > 0; if (on && !live) { live = true; last = 0; requestAnimationFrame(frame); } live = on; });
})();
