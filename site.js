"use strict";
const $ = id => document.getElementById(id);
const calm = matchMedia("(prefers-reduced-motion:reduce)");
const wait = ms => new Promise(done => setTimeout(done, calm.matches ? Math.min(ms, 60) : ms));

/* ---- The computer -------------------------------------------------------------- */

const DISHES = [["Margherita pizza", 12, /pizza|margherita|usual/, ["Olives", "Basil", "Extra cheese"]], ["Chicken shawarma", 7, /shawarma|wrap|chicken|sandwich/, ["Garlic sauce", "Pickles", "Chips"]], ["Falafel bowl", 9, /falafel|bowl|salad|vegan|veg/, ["Hummus", "Tomato", "Pickles"]]];
const CLASSES = [
  ["History", /histor|rome|roman|essay|english/, "Why did Rome fall?", "Read the sheet, then answer in about 40 words.", "Rome grew too big to defend and too expensive to run. Emperors raised taxes to pay the army, trade slowed, and new rulers kept fighting for the throne. By 476 there was little left in the west to hold together.", "rome", "The last emperor in the west lost his throne in 476. Your answer needs two reasons: one about money, one about power."],
  ["Biology", /biolog|plant|science/, "How do plants make food?", "Read the sheet, then explain it to a ten year old.", "Plants cook with sunlight. Their leaves take in air, their roots drink water, and the green in the leaves uses light to turn both into sugar. The oxygen left over is what we breathe.", "leaf", "Leaves are green because of chlorophyll, which catches light. Your answer has to name three things a plant needs."],
  ["Maths", /math|algebra|equation|solve/, "Solve 3x + 7 = 22", "Read the sheet, then show your working.", "Take 7 from both sides, so 3x = 15. Divide both sides by 3, so x = 5. To check it: 3 times 5 is 15, and 15 + 7 is 22.", "shapes", "Do the same thing to both sides, one step at a time. Always put your answer back in to check it."],
];
const MAIL = [["Big Deals Daily", "48 hours only! 70% off everything", 0], ["Sara", "Are you coming on Thursday? I need to book the table", 1], ["StreamBox", "New this week, picked for you", 0], ["Mr. Haddad", "Our meeting is at 3 today, not at 4", 1], ["Shoe Club", "You left something in your basket", 0], ["City Library", "Your book is due back tomorrow", 1]];
const SMALL = "This drawn one only knows food, school, email and ideas. The real one works in the apps on your computer.";

const desk = $("desk"), ask = $("ask"), glider = $("glider"), resting = $("resting"), screen = $("screen"), log = $("log");
let turn = 0, busy = false, loud = 0, at = null, touched = false;

/** el("li.on", "text" or children...) */
function el(kind, ...inside) {
  const [tag, ...names] = kind.split("."), e = document.createElement(tag || "div");
  if (names.length) e.className = names.join(" ");
  if (tag === "button") e.type = "button";
  e.append(...inside);
  return e;
}

function say(words) {
  $("reply").textContent = words;
  $("reply").classList.toggle("on", !!words);
}

/** Another app comes up on the drawn screen. */
function show(app, ...inside) {
  $("title").textContent = app;
  screen.replaceChildren(...inside);
  screen.scrollTop = 0;
  if (!calm.matches) screen.animate([{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { duration: 320, easing: "cubic-bezier(.16,1,.3,1)" });
}

function step(words) {
  log.querySelector(".now")?.classList.remove("now");
  log.append(el("li.now", words));
}

class Stopped extends Error {}

/** Everything a job does goes through here, so Stop works between any two steps. */
function steps(mine) {
  const check = () => { if (mine !== turn) throw new Stopped(); };
  return {
    check,
    async rest(ms) { await wait(ms); check(); },
    /** The pointer flies in a soft arc and lands with its tip on the thing. */
    async fly(thing) {
      check();
      const hold = screen.getBoundingClientRect(), there = thing.getBoundingClientRect();
      if (screen.contains(thing) && (there.bottom > hold.bottom || there.top < hold.top)) screen.scrollTop += there.top - hold.top - 60;
      const box = desk.getBoundingClientRect(), t = thing.getBoundingClientRect();
      const x = t.left - box.left + Math.min(t.width / 2, 90) - 8, y = t.top - box.top + t.height / 2 - 7;
      const o = resting.getBoundingClientRect();
      const from = at || [o.left - box.left, o.top - box.top];
      resting.classList.add("out");
      glider.style.opacity = 1;
      const far = Math.hypot(x - from[0], y - from[1]), lift = Math.min(46, far * .14);
      if (!calm.matches) {
        await glider.animate([
          { transform: `translate(${from[0]}px,${from[1]}px)`, easing: "cubic-bezier(.5,0,.8,.6)" },
          { transform: `translate(${(from[0] + x) / 2}px,${(from[1] + y) / 2 - lift}px)`, easing: "cubic-bezier(.2,.5,.2,1)" },
          { transform: `translate(${x}px,${y}px)` }], { duration: Math.min(680, 260 + far * .6), fill: "forwards" }).finished.catch(() => {});
        check();                                  // Stopped on the way: home() already has the pointer.
      }
      glider.style.transform = `translate(${x}px,${y}px)`;
      at = [x, y];
      check();
    },
    async press(thing) {
      if (thing) await this.fly(thing);
      if (!calm.matches) {
        glider.animate([{ scale: 1 }, { scale: .82 }, { scale: 1 }], { duration: 170 });
        thing?.animate([{ scale: 1 }, { scale: .97 }, { scale: 1 }], { duration: 220 });
      }
      const g = glider.getBoundingClientRect();
      scene.ripple(g.left, g.top + 60);
      await this.rest(160);
    },
    async type(into, text, pace = 38) {
      into.classList.add("typing");
      for (const word of text.split(/(?<= )/)) {
        into.append(word);
        if (into.getBoundingClientRect().bottom > screen.getBoundingClientRect().bottom) screen.scrollTop = screen.scrollHeight;
        await this.rest(pace);
      }
      into.classList.remove("typing");
    },
  };
}

async function home() {
  if (!resting.classList.contains("out")) return;
  const box = desk.getBoundingClientRect(), o = resting.getBoundingClientRect(), now = new DOMMatrix(getComputedStyle(glider).transform);
  at = [now.e, now.f];                            // Also from the middle of a flight.
  const x = o.left - box.left, y = o.top - box.top;
  if (!calm.matches) await glider.animate([{ transform: `translate(${at[0]}px,${at[1]}px)` }, { transform: `translate(${x}px,${y}px)` }], { duration: 460, easing: "cubic-bezier(.16,1,.3,1)", fill: "forwards" }).finished.catch(() => {});
  if (busy) return;
  glider.getAnimations().forEach(a => a.cancel());
  glider.style.opacity = 0;
  resting.classList.remove("out");
  at = null;
}

/** The question the real one asks. The visitor answers it, the pointer never does. */
function question(words, detail, yes, no) {
  const card = el("div.card"), said = el("p.said", "Only you can press this."), a = el("button.no", "No"), b = el("button.yes", "Allow");
  said.setAttribute("role", "status");
  const end = text => { said.textContent = text; a.disabled = b.disabled = true; card.classList.add("over"); };
  a.onclick = () => end(no);
  b.onclick = () => end(yes);
  card.append(el("p.q", words), ...(detail ? [el("blockquote", detail)] : []), el("div.two", a, b), said);
  log.append(el("li.wide", card));
  if (!calm.matches) card.animate([{ opacity: 0, scale: .94 }, { opacity: 1, scale: 1 }], { duration: 380, easing: "cubic-bezier(.16,1,.3,1)" });
}

const first = text => text.charAt(0).toUpperCase() + text.slice(1);

function photo(name, kind) {
  const p = el("img." + kind);
  p.src = `files/${name}.webp`;
  p.alt = "";
  p.width = p.height = 160;
  return p;
}

/* The screens. Each can be used by hand too. */
function kitchen() {
  const total = el("b", "$0"), sum = { cost: 0 };
  const rows = DISHES.map(([name, price, , extras], i) => {
    const add = el("button.add", "Add"), ticks = extras.map(x => el("button.tick.on", x)), row = el("li.dish", photo(["pizza", "shawarma", "falafel"][i], "food"), el("div", el("b", name), el("div.ticks", ...ticks)), el("span", "$" + price), add);
    ticks.forEach(t => { t.setAttribute("aria-pressed", "true"); t.onclick = () => t.setAttribute("aria-pressed", t.classList.toggle("on")); });
    add.onclick = () => { sum.cost += price; total.textContent = "$" + sum.cost; add.textContent = "Added"; row.classList.add("in"); };
    return row;
  });
  const pay = el("button.main", "Go to payment");
  pay.onclick = () => say(sum.cost ? "Paying is always your own click." : "The basket is empty.");
  show("Corner Kitchen", el("ul.menu", ...rows), el("div.foot", el("span", "Basket ", total), pay));
  return { rows, pay, sum };
}
function school() {
  const rows = CLASSES.map(c => { const b = el("button.class", photo(c[5], "cover"), el("b", c[0]), el("span", "1 assignment due")); b.onclick = () => assignment(c); return b; });
  show("Classroom", el("h3", "Your classes"), el("div.classes", ...rows));
  return rows;
}
function assignment(c) {
  const start = el("button.main", "Open a document"), task = el("p", c[3]), sheet = el("button.clip", photo(c[5], "thumb"), el("span", el("b", c[0] + " sheet"), "Attached, 1 page"));
  start.onclick = () => paper(c);
  sheet.onclick = () => attached(c);
  show("Classroom", el("p.small", c[0] + ", due tomorrow"), el("h3", c[2]), task, sheet, start);
  return { start, task, sheet };
}
function attached(c) {
  const text = el("p", c[6]), back = el("button.main", "Back to the assignment");
  back.onclick = () => assignment(c);
  show(c[0] + " sheet", el("div.paper", photo(c[5], "wide"), text), back);
  return { text, back };
}
function paper(c) {
  const text = el("p.writing");
  show("Document", el("div.sheet", el("h3", c[2]), text));
  return text;
}
function inbox() {
  const rows = MAIL.map(([who, what, matters]) => { const li = el("li.mail", el("b", who), el("span", what)); li.dataset.matters = matters; return li; });
  show("Inbox", el("ul.mails", ...rows));
  return rows;
}

const JOBS = {
  async food(s, t) {
    const i = Math.max(0, DISHES.findIndex(d => d[2].test(t))), d = DISHES[i];
    step("Opening Corner Kitchen");
    const page = kitchen(), row = page.rows[i], ticks = [...row.querySelectorAll(".tick")];
    await s.rest(420);
    const without = ticks.filter(x => new RegExp(`\\b(no|without|not?|hold the|skip the|minus)\\b[^,.]*\\b${x.textContent.toLowerCase().split(" ").pop().replace(/s$/, "")}`).test(t));
    for (const x of without) {
      step(`Leaving out the ${x.textContent.toLowerCase()}`);
      await s.press(x);
      x.click();
    }
    const many = /\b(two|2)\b/.test(t) ? 2 : /\b(three|3)\b/.test(t) ? 3 : 1;
    step(`Adding ${many > 1 ? many + " × " : ""}${d[0].toLowerCase()}`);
    for (let k = 0; k < many; k++) { await s.press(row.querySelector(".add")); row.querySelector(".add").click(); }
    const no = el("button.add", "No thanks"), offer = el("div.offer", el("b", "Add a drink for $3?"), el("span"), el("button.add", "Add it"), no);
    screen.append(offer);
    if (!calm.matches) offer.animate([{ opacity: 0, translate: "0 24px" }, { opacity: 1, translate: "0 0" }], { duration: 220, easing: "cubic-bezier(.16,1,.3,1)" });
    step("No thanks to the extras");
    await s.press(no);
    offer.remove();
    await s.press(page.pay);
    step("Stopping before the money");
    await s.rest(250);
    question(`Pay $${page.sum.cost} to Corner Kitchen?`, "", "Paid. In this drawing, anyway.", "Nothing was paid. It stays in the basket.");
    return `Your ${d[0].split(" ").pop()} is ready to pay${without.length ? ", without " + without.map(x => x.textContent.toLowerCase()).join(" or ") : ""}.`;
  },
  async school(s, t) {
    const i = Math.max(0, CLASSES.findIndex(c => c[1].test(t))), c = CLASSES[i];
    step("Opening Classroom with your school account");
    const rows = school();
    await s.rest(450);
    step(`Going to ${c[0]}`);
    await s.press(rows[i]);
    let page = assignment(c);
    step("Reading the newest assignment");
    await s.fly(page.task);
    await s.rest(500);
    await s.press(page.sheet);
    const sheet = attached(c);
    step("Reading the sheet that’s attached");
    await s.fly(sheet.text);
    await s.rest(900);
    await s.press(sheet.back);
    page = assignment(c);
    await s.press(page.start);
    step("Writing a draft");
    const text = paper(c);
    await s.fly(text);
    await s.type(text, c[4]);
    step("Checking it against the task");
    await s.rest(500);
    return "The draft is done. Read it, make it yours, then hand it in.";
  },
  async mail(s, t, text) {
    const told = /\b(?:tell|answer|reply to|write to|email|message)\s+(sara|mr\.? haddad|haddad|him|her)?\s*(?:that\s+|and say\s+|saying\s+)?(.*)/i.exec(text), answer = told && told[2].length > 3 && /\b(tell|answer|reply|write)\b/.test(t) && !/\b(inbox|important|matters)\b/.test(told[2]);
    step("Opening your inbox");
    const rows = inbox();
    await s.rest(420);
    if (answer) {
      const boss = /haddad|boss|teacher|him\b/i.test(told[1] || ""), row = rows[boss ? 3 : 1], who = boss ? "Mr. Haddad" : "Sara";
      step(`Finding ${who}`);
      await s.press(row);
      const words = first(told[2].replace(/[.!]*$/, "") + ".").replace(/\bi\b/g, "I").replace(/\bi'm\b/gi, "I’m");
      const body = el("p.writing");
      show("Reply to " + who, el("p.small", MAIL[boss ? 3 : 1][1]), body);
      step("Writing your answer");
      await s.fly(body);
      await s.type(body, words, 90);
      question(`Send this to ${who}?`, words, "Sent. In this drawing, anyway.", "Nothing was sent.");
      return "It’s written. Sending needs your yes.";
    }
    step("Reading all six");
    for (const r of rows) {
      await s.fly(r);
      r.classList.add(r.dataset.matters === "1" ? "hot" : "cold");
      await s.rest(60);
    }
    step("Three matter, three are ads");
    await s.rest(300);
    return "Sara needs a yes for Thursday. Your meeting is at 3 now, not 4. And a library book is due tomorrow.";
  },
  async idea(s, t, text) {
    const idea = first(text.replace(/^.*?\b(?:idea|build|make|create|start)\b(?: me)?(?: is)?[\s:,-]*(?:for\s+|of\s+|about\s+)?/i, "").replace(/[.!]*$/, "").trim() || "an app that tracks my gym days");
    step("Writing your idea down");
    const note = el("p.writing"), plan = el("ul.plan"), sheet = el("div.sheet", el("h3", "Your idea"), note, plan);
    show("Notes", sheet);
    await s.fly(note);
    await s.type(note, idea + ".", 70);
    step("Splitting the work");
    for (const x of ["Claude builds it", "ChatGPT writes the words", "Zenglide checks both"]) { plan.append(el("li", x)); await s.rest(260); }
    await s.rest(500);
    const talk = (name, asks) => { const box = el("p.writing"), bar = el("i.bar2"), out = el("p.out"); return { name, asks, box, bar, out, all: el("section.ai", el("b", name), box, bar, out) }; };
    const a = talk("Claude", `Build a first version: ${idea.charAt(0).toLowerCase() + idea.slice(1)}. Keep it to one screen.`), b = talk("ChatGPT", "Write the name, the welcome text and three button labels for it.");
    show("Claude and ChatGPT", el("div.ais", a.all, b.all));
    for (const x of [a, b]) {
      step(`Telling ${x.name} what to do`);
      await s.fly(x.box);
      await s.type(x.box, x.asks, 34);
      x.bar.classList.add("go");
    }
    step("Waiting, then checking");
    await s.rest(1500);
    a.out.textContent = "First version ready";
    await s.fly(a.out);
    await s.rest(350);
    b.out.textContent = "Name and texts ready";
    await s.fly(b.out);
    await s.rest(300);
    step("One button has no text, so back it goes");
    a.bar.classList.remove("go");
    a.out.textContent = "";
    await s.fly(a.box);
    a.box.textContent = "";
    await s.type(a.box, "The main button is empty. Call it Start.", 45);
    a.bar.classList.add("go");
    await s.rest(1300);
    const start = el("button.main", "Start"), name = idea.replace(/^(an?|the)\s+/i, "").replace(/^(app|game|site|website)\s+(that|about|for|to|where)\s+/i, "");
    start.onclick = () => { start.textContent = "It works"; say("Now tell it what to change."); };
    show("Your first version", el("div.mini", el("h3", first(name)), el("p", "Welcome. Let’s begin."), start));
    await s.fly(start);
    await s.rest(300);
    return "The first version is ready. Press Start to try it. Your idea is in your notes too.";
  },
  async show(s, t, text, where) {
    $(where).scrollIntoView({ behavior: calm.matches ? "auto" : "smooth" });
    await s.rest(300);
    return "Here you go.";
  },
};

/** Which job the words are about. */
function understand(text) {
  const t = text.toLowerCase().replace(/[’‘]/g, "'");
  if (/\b(idea|build|startup|project|claude|chatgpt|chat gpt|gemini)\b|\b(make|create)\b.*\b(app|game|site|website|business)\b/.test(t)) return ["idea"];
  if (/\b(assignment|homework|class|classroom|essay|school|histor\w*|biolog\w*|maths?|study|exam)\b/.test(t)) return ["school"];
  if (/\b(e?-?mails?|inbox|sara|haddad|reply|messages?)\b/.test(t)) return ["mail"];
  if (/\b(order|food|pizza|shawarma|falafel|hungry|lunch|dinner|eat|usual)\b/.test(t)) return ["food"];
  if (/\b(cost|price|free|how much)\b/.test(t)) return ["show", "cost"];
  if (/\b(safe|trust|privacy|private)\b/.test(t)) return ["show", "trust"];
  if (/\b(download|install|get zenglide)\b/.test(t)) return ["show", "get"];
  return null;
}

async function run(text) {
  touched = true;                                 // From here on it no longer shows off by itself.
  const mine = ++turn, s = steps(mine);
  hear?.abort();
  busy = true;
  desk.classList.add("busy");
  scene.spin();
  $("goname").textContent = "Stop";
  say("");
  log.replaceChildren(el("li.asked", "“" + text + "”"));
  try {
    await s.rest(200);
    const job = understand(text);
    const words = job ? await JOBS[job[0]](s, text.toLowerCase().replace(/[’‘]/g, "'"), text, job[1]) : SMALL;
    log.querySelector(".now")?.classList.remove("now");
    say(words);
  } catch (e) {
    if (!(e instanceof Stopped)) throw e;
    if (mine !== turn && busy) return;            // A newer order took over.
  } finally {
    if (mine === turn || !busy) rest();
  }
}

function rest() {
  busy = false;
  desk.classList.remove("busy");
  $("goname").textContent = "Do it";
  home();
}

function stop() {
  if (!busy) return;
  turn++;
  rest();
  log.querySelector(".now")?.classList.remove("now");
  say("Stopped.");
}

$("bar").addEventListener("submit", e => {
  e.preventDefault();
  touched = true;
  if (busy) return stop();
  const text = ask.value.trim();
  if (!text) return ask.focus();
  ask.value = "";
  run(text);
});
addEventListener("keydown", e => { if (e.key === "Escape") { stop(); hear?.abort(); } });
ask.addEventListener("focus", () => { touched = true; });
screen.addEventListener("pointerdown", () => { touched = true; });
document.addEventListener("click", e => {
  const b = e.target.closest("[data-try]");
  if (!b) return;
  touched = true;
  const r = desk.getBoundingClientRect();
  if (r.top < -120 || r.top > innerHeight * .6) desk.scrollIntoView({ behavior: calm.matches ? "auto" : "smooth", block: "start" });
  run(b.dataset.try || b.textContent.replace(/[“”]/g, ""));
});
addEventListener("resize", () => { if (!busy) home(); });

/* Really talking to it, where the browser can turn speech into text. */
const Ear = window.SpeechRecognition || window.webkitSpeechRecognition;
let hear = null;
if (Ear) {
  $("mic").hidden = $("micnote").hidden = false;
  $("mic").addEventListener("click", () => {
    touched = true;
    if (hear) return hear.stop();
    stop();
    say("");
    const mine = hear = new Ear();
    mine.lang = "en-US";
    mine.interimResults = true;
    const over = () => { if (hear === mine) hear = null; desk.classList.toggle("hearing", !!hear); ask.placeholder = "Tell it what to do"; };
    mine.onresult = e => { ask.value = [...e.results].map(r => r[0].transcript).join(""); loud = 1; };
    mine.onerror = e => { if (e.error !== "aborted") say(e.error === "no-speech" ? "I didn’t hear anything. Try again, or type it." : "The microphone isn’t available here. You can type it."); };
    mine.onend = () => { const text = ask.value.trim(), mineStill = hear === mine; over(); if (mineStill && text) { ask.value = ""; run(text); } };
    try { mine.start(); desk.classList.add("hearing"); ask.placeholder = "Listening"; } catch { over(); }
  });
}
kitchen();

/* It shows what it can do once, by itself, unless somebody is quicker. */
(async () => {
  if (calm.matches) return;
  await wait(1500);
  const words = "Order my usual pizza, no olives";
  for (let i = 1; i <= words.length; i++) {
    if (touched) { if (i > 1 && ask.value === words.slice(0, i - 1)) ask.value = ""; return; }
    ask.value = words.slice(0, i);
    loud = .8;
    await wait(34);
  }
  await wait(350);
  if (touched || document.hidden) { if (ask.value === words) ask.value = ""; return; }
  ask.value = "";
  run(words);
})();

/* ---- The circle: the same sky as behind the page, in small -------------------------- */

const orb = $("orb").getContext("2d");
function circle(time) {
  const g = orb, n = 160, w = time * .55;
  g.globalCompositeOperation = "source-over";
  g.clearRect(0, 0, n, n);
  g.save();
  g.beginPath(); g.arc(80, 80, 74, 0, 7); g.clip();
  const deep = g.createLinearGradient(0, 0, 0, n);
  deep.addColorStop(0, "#0a1330"); deep.addColorStop(1, "#123058");
  g.fillStyle = deep; g.fillRect(0, 0, n, n);
  g.globalCompositeOperation = "lighter";
  for (const [k, base, tall, low, high] of [[0, 78, 66, "158,146,255", "255,158,216"], [1, 112, 74, "110,250,200", "128,130,255"]]) for (let x = 0; x < n; x += 2) {
    const foot = base + 11 * Math.sin(x * .034 + w + k * 2.4) + 5 * Math.sin(x * .061 - w * 1.3 + k), up = tall * (.8 + .2 * Math.sin(x * .045 - w + k * 2)) * (1 + .35 * loud), glow = .62 + .3 * Math.sin(x * .05 + w * 1.6 + k * 1.7);
    const ray = g.createLinearGradient(0, foot - up, 0, foot + 7);
    ray.addColorStop(0, `rgba(${high},0)`); ray.addColorStop(.45, `rgba(${high},${.38 * glow})`); ray.addColorStop(.88, `rgba(${low},${.95 * glow})`); ray.addColorStop(1, `rgba(${low},0)`);
    g.fillStyle = ray; g.fillRect(x, foot - up, 2, up + 7);
  }
  g.restore();
  g.globalCompositeOperation = "source-over";
  const rim = g.createLinearGradient(0, 0, n, n);
  rim.addColorStop(.1, "#86facc"); rim.addColorStop(.5, "#9e92ff"); rim.addColorStop(.9, "#ff9ed8");
  g.strokeStyle = rim; g.lineWidth = 5; g.beginPath(); g.arc(80, 80, 75, 0, 7); g.stroke();
}

/* ---- The sky ------------------------------------------------------------------------ */

const VERT = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
const FRAG = `precision highp float;
uniform vec2 size;uniform float t,stir;uniform vec2 hand;
float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float f(vec2 p){return .55*n(p)+.28*n(p*2.03+7.)+.17*n(p*4.1+19.);}
void main(){
  vec2 uv=gl_FragCoord.xy/size;float wide=size.x/size.y;vec2 q=vec2(uv.x*wide,uv.y);
  float up=uv.y;
  vec3 c=mix(vec3(.50,.61,.77),vec3(.14,.27,.46),smoothstep(0.,.24,up));
  c=mix(c,vec3(.045,.12,.25),smoothstep(.16,.55,up));c=mix(c,vec3(.025,.06,.14),smoothstep(.55,1.,up));
  vec2 g=gl_FragCoord.xy/3.;vec2 id=floor(g);float s=h(id);
  float star=step(.9975,s)*smoothstep(.5,.0,length(fract(g)-.5))*smoothstep(.35,.8,up)*(.5+.5*sin(t*1.4+s*900.));
  vec3 light=vec3(0.);
  for(int i=0;i<3;i++){
    float k=float(i),w=t*.045;
    float bend=(f(vec2(q.x*.9+k*4.7-w,k*3.1+w*.6))-.5)*.5+sin(q.x*1.5+k*2.2+w*2.)*.045;
    bend+=.05*stir*exp(-pow((uv.x-hand.x)*4.,2.));
    float line=.60+k*.125+bend,d=up-line;
    float veil=d>0.?exp(-d*(6.5-k))*smoothstep(0.,.035,d):0.;
    float fold=.35+.65*f(vec2(q.x*2.2+k*9.+w*3.,up*.7-w));
    vec3 low=vec3(.42,.98,.78),mid=vec3(.55,.52,1.),top=vec3(1.,.55,.82);
    float rise=clamp(d*3.4,0.,1.);
    vec3 col=mix(mix(low,mid,smoothstep(0.,.5,rise)),top,smoothstep(.45,1.,rise));
    light+=col*veil*fold*(.62-.13*k)*(1.+.5*stir);
  }
  light*=smoothstep(.2,.5,up);
  c+=star*(1.-min(1.,light.g));c+=light*(1.-c*.6);
  c+=(h(gl_FragCoord.xy+fract(t))-.5)/200.;
  gl_FragColor=vec4(c,1.);
}`;
let paint = null;
(function sky() {
  const canvas = $("sky"), gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
  if (!gl) return canvas.remove();                 // The painted background stays.
  const make = (kind, code) => { const s = gl.createShader(kind); gl.shaderSource(s, code); gl.compileShader(s); return s; };
  const pro = gl.createProgram();
  gl.attachShader(pro, make(gl.VERTEX_SHADER, VERT)); gl.attachShader(pro, make(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(pro);
  if (!gl.getProgramParameter(pro, gl.LINK_STATUS)) return canvas.remove();
  gl.useProgram(pro);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0); gl.bindAttribLocation(pro, 0, "p"); gl.vertexAttribPointer(gl.getAttribLocation(pro, "p"), 2, gl.FLOAT, false, 0, 0);
  const u = name => gl.getUniformLocation(pro, name), U = { size: u("size"), t: u("t"), stir: u("stir"), hand: u("hand") };
  let hand = [.6, .5], goal = [.6, .5], share = .5, slow = 0;
  const fit = () => {
    const w = Math.max(1, Math.round(canvas.clientWidth * share)), h = Math.max(1, Math.round(canvas.clientHeight * share));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
  };
  addEventListener("pointermove", e => { goal = [e.clientX / innerWidth, .5]; }, { passive: true });
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); paint = null; canvas.remove(); });
  paint = (time, gap) => {
    slow = slow * .95 + gap * .05;
    if (slow > .03 && share > .26) { share -= .12; slow = .016; }     // An old computer gets a softer sky instead of a jerky one.
    fit();
    hand[0] += (goal[0] - hand[0]) * .04;
    gl.uniform2f(U.size, canvas.width, canvas.height); gl.uniform1f(U.t, time + 40); gl.uniform1f(U.stir, loud); gl.uniform2f(U.hand, hand[0], hand[1]);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
})();

let last = 0, seen = true, running = false;
function frame(now) {
  if (!seen || document.hidden) { running = false; return; }
  const time = now / 1000, gap = Math.min(.1, time - last);
  last = time;
  loud += ((busy ? .75 : 0) - loud) * Math.min(1, gap * 4);
  circle(time);
  if (paint) paint(time, gap);
  scene.draw(time, gap, calm.matches);
  if (calm.matches) { running = false; return; }
  requestAnimationFrame(frame);
}
function wake() { if (!running) { running = true; last = performance.now() / 1000; requestAnimationFrame(frame); } }
new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) wake(); }).observe($("top"));
document.addEventListener("visibilitychange", wake);
addEventListener("resize", wake);
wake();

/* ---- The rest of the page ------------------------------------------------------------ */

/* Download stays in reach once the first screen is gone, until the downloads themselves are there. */
{
  const near = { top: true, get: false }, dock = $("dock"), eye = new IntersectionObserver(all => { for (const e of all) near[e.target.id] = e.isIntersecting; dock.classList.toggle("on", !near.top && !near.get); });
  eye.observe($("top"));
  eye.observe($("get"));
}

/* The photo in the hexagon turns over to the sentence under the pointer. */
(() => {
  const hex = $("hex"), rows = [...document.querySelectorAll("#uses > div")], faces = [...hex.children];
  let side = 0, showing = "", half = 0, waiting = 0;
  const to = row => {
    const pic = row.dataset.pic;
    if (pic === showing) return;
    showing = pic;
    side = 1 - side;
    half += 180;
    faces[side].style.backgroundImage = `url(files/${pic}.webp)`;
    hex.style.setProperty("--turn", half + "deg");
    rows.forEach(r => r.classList.toggle("on", r === row));
  };
  rows.forEach(r => {
    r.addEventListener("pointerenter", () => { clearTimeout(waiting); waiting = setTimeout(to, 70, r); });
    r.addEventListener("focusin", () => to(r));
  });
  new IntersectionObserver(([e], me) => {
    if (!e.isIntersecting) return;
    me.disconnect();
    rows.forEach(r => { new Image().src = `files/${r.dataset.pic}.webp`; });
    to(rows[0]);
  }, { rootMargin: "400px" }).observe(hex);
  hex.parentElement.addEventListener("pointermove", e => {
    const b = hex.getBoundingClientRect();
    hex.style.setProperty("--x", ((e.clientX - b.left - b.width / 2) / innerWidth * 22).toFixed(1) + "deg");
    hex.style.setProperty("--y", ((b.top + b.height / 2 - e.clientY) / innerHeight * 18).toFixed(1) + "deg");
  });
})();

new IntersectionObserver(([e], me) => { if (e.isIntersecting) { e.target.classList.add("play"); me.disconnect(); } }, { threshold: .5 }).observe($("track"));

const asking = $("asking"), said = asking.querySelector(".said");
asking.querySelector(".yes").addEventListener("click", () => { said.textContent = "Allowed. Only now would it be sent."; });
asking.querySelector(".no").addEventListener("click", () => { said.textContent = "Nothing was sent."; });

/* The visitor's own system comes first. A phone gets a way to take the page along. */
const agent = navigator.userAgent, touch = navigator.maxTouchPoints > 1;
const phone = /Android|iPhone|iPod|iPad/.test(agent) || /Macintosh/.test(agent) && touch;
const system = phone ? "" : /Windows/.test(agent) ? "windows" : /Mac/.test(agent) ? "mac" : /Linux|X11/.test(agent) ? "linux" : "";
if (system) document.querySelector(`[data-os=${system}]`).classList.add("mine");
$("phone").hidden = !phone;
$("send").addEventListener("click", async () => {
  const url = document.querySelector("link[rel=canonical]").href;
  try {
    if (navigator.share) await navigator.share({ title: document.title, url });
    else { await navigator.clipboard.writeText(url); $("sent").textContent = "Link copied."; }
  } catch (e) { if (e.name !== "AbortError") $("sent").textContent = url; }
});
