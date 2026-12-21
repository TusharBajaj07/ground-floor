// The page works without this file. It adds the belt, the two-pane reader, filters and X posts.
(() => {
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  document.documentElement.classList.add("js");

  // X's own post frame. No X script runs on this page, and nothing loads before the click.
  const frames = new Map();
  addEventListener("message", (e) => {
    if (e.origin !== "https://platform.twitter.com") return;
    const m = e.data?.["twttr.embed"], size = m?.method === "twttr.private.resize" && m.params?.[0];
    const f = size && [...frames.keys()].find((x) => x.contentWindow === e.source);
    if (!f || !(size.height > 0)) return;
    f.style.height = Math.min(Math.ceil(size.height), 1600) + "px"; frames.get(f)?.();
  });
  document.addEventListener("click", (e) => {
    const b = e.target.closest(".play"); if (!b) return;
    const box = document.createElement("div"), f = document.createElement("iframe"), a = document.createElement("a");
    box.className = "post"; f.title = "Launch post on X"; f.allow = "fullscreen; encrypted-media; picture-in-picture";
    f.src = "https://platform.twitter.com/embed/Tweet.html?dnt=true&hideThread=true&id=" + encodeURIComponent(b.dataset.id);
    a.href = b.dataset.url; a.rel = "noopener"; a.textContent = "Open it on X";
    b.disabled = true; b.lastChild.textContent = "Loading the post";
    const late = setTimeout(() => { b.remove(); f.remove(); frames.delete(f); a.textContent = "The post could not load here. Open it on X"; }, 10000);
    frames.set(f, () => { clearTimeout(late); b.remove(); });
    box.append(f, a); b.after(box);
  });

  // Long lists start short.
  for (const ul of $$("[data-cut]")) {
    const rest = [...ul.children].slice(+ul.dataset.cut); if (!rest.length) continue;
    rest.forEach((x) => (x.hidden = true));
    const b = document.createElement("button"); b.type = "button"; b.className = "more"; b.textContent = `Show ${rest.length} more`;
    b.onclick = () => { rest.forEach((x) => (x.hidden = false)); b.remove(); (rest[0].querySelector("a") || rest[0]).focus?.(); };
    ul.after(b);
  }

  const rows = $$(".launch"), stage = $("#stage"); if (!rows.length || !stage) return;
  const pane = $("#pane"), wide = matchMedia("(min-width: 62rem)"), calm = matchMedia("(prefers-reduced-motion: reduce)");
  const items = rows.map((el) => ({ el, details: $("details", el), detail: $(".detail", el), name: $(".name", el).textContent, line: $(".line", el).textContent, when: $("time", el).textContent, age: Math.round((Date.parse(stage.dataset.today) - Date.parse(el.dataset.day)) / 864e5) }));
  let now = null, arm = null;
  const shown = () => items.filter((i) => !i.el.hidden);

  function select(it, { open = false, jump = false } = {}) {
    if (!it) return;
    if (now && now !== it) { now.details.append(now.detail); now.details.open = false; now.el.removeAttribute("aria-current"); }
    if (it.el.classList.contains("late")) openAll();
    now = it; it.el.setAttribute("aria-current", "true");
    if (wide.matches) { pane.hidden = false; it.details.open = false; pane.replaceChildren(it.detail); pane.scrollTop = 0; }
    else { pane.hidden = true; it.details.append(it.detail); if (open) it.details.open = true; }
    const cap = $("#caption"); cap.hidden = false; $("strong", cap).textContent = it.name; $("span", cap).textContent = `${it.when}. ${it.line}`;
    $("a", cap).href = "#" + (wide.matches ? "robotics" : it.el.id);
    const s = shown(), i = s.indexOf(it); $("#newer").disabled = i <= 0; $("#older").disabled = i < 0 || i >= s.length - 1;
    if (jump) history.replaceState(null, "", "#" + it.el.id);
    arm?.reach(it);
  }
  const step = (d) => { const s = shown(), i = s.indexOf(now); select(s[Math.max(0, Math.min(s.length - 1, i + d))]); };
  $("#newer").onclick = () => step(-1); $("#older").onclick = () => step(1);
  $("#caption a").addEventListener("click", () => { if (!wide.matches && now) now.details.open = true; });
  for (const it of items) $("summary", it.el).addEventListener("click", (e) => {
    if (wide.matches) { e.preventDefault(); select(it, { jump: true }); }
    else if (!it.details.open) { e.preventDefault(); const y = it.el.getBoundingClientRect().top; select(it, { open: true, jump: true }); scrollBy({ top: it.el.getBoundingClientRect().top - y, behavior: "instant" }); }
  });
  $("#list").addEventListener("keydown", (e) => {
    const d = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (!d || !wide.matches) return;
    e.preventDefault(); const s = shown(), at = s.findIndex((i) => i.el.contains(document.activeElement)), n = s[at + d];
    if (n) { select(n, { jump: true }); $("summary", n.el).focus(); }
  });

  // Filters
  const on = { india: false, video: false }; $(".filters").hidden = false;
  for (const k of ["india", "video"]) $("#" + k)?.addEventListener("click", (e) => {
    on[k] = !on[k]; e.currentTarget.setAttribute("aria-pressed", on[k]);
    for (const i of items) { i.el.hidden = (on.india && i.el.dataset.india !== "1") || (on.video && i.el.dataset.video !== "1"); i.box?.classList.toggle("off", i.el.hidden); }
    if (late.length) openAll();
    const s = shown(); $("#none").hidden = s.length > 0; if (s.length) select(s.includes(now) ? now : s[0]);
  });

  // The belt and the arm
  const svg = $("svg", stage), NS = "http://www.w3.org/2000/svg";
  const el = (tag, attrs = {}, parent = svg) => { const n = document.createElementNS(NS, tag); for (const k in attrs) n.setAttribute(k, attrs[k]); parent.append(n); return n; };
  function build() {
    svg.replaceChildren(); stage.hidden = false;
    const W = stage.clientWidth, H = stage.clientHeight, small = W < 768, days = small ? 13 : 30, beltY = H - 56;
    const L = Math.max(96, Math.min(215, W * .17)), g = L / 215, pad = small ? 22 : Math.max(56, (W - 1312) / 2 + 56);
    const right = W - pad - L * .95, gap = (right - pad) / days, size = Math.min(gap - (small ? 3 : 5), 34), X = (age) => right - age * gap;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const back = el("g"), boxes = el("g");
    // belt
    el("rect", { x: -10, y: beltY, width: W + 20, height: 9, class: "arm-k" }, back); el("rect", { x: -10, y: beltY + 9, width: W + 20, height: 21, class: "belt" }, back); el("rect", { x: -10, y: beltY + 30, width: W + 20, height: 40, class: "arm-k" }, back);
    for (let x = 14; x < W; x += 34) { el("circle", { cx: x, cy: beltY + 19, r: 7, class: "arm-s" }, back); el("circle", { cx: x, cy: beltY + 19, r: 2.2, class: "arm-k" }, back); }
    const label = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
    for (let a = 0; a <= days; a += small ? 4 : 5) {
      el("path", { class: "tick", d: `M${X(a)} ${beltY + 30}v6` }, back);
      el("text", { x: X(a), y: beltY + 51, class: "day" }, back).textContent = a ? label.format(Date.parse(stage.dataset.today) - a * 864e5) : "Today";
    }
    // boxes, stacked when a day has several
    const pile = {};
    for (const it of items) {
      it.box = null; if (it.age > days || it.age < 0) continue;
      const n = (pile[it.age] = (pile[it.age] || 0) + 1) - 1; it.x = X(it.age); it.y = beltY - (n + 1) * (size + 1.5);
      const b = it.box = el("g", { class: "box" + (it.el.hidden ? " off" : ""), transform: `translate(${it.x} ${it.y})` }, boxes), h = size / 2;
      el("rect", { x: -h, y: 0, width: size, height: size, rx: 2 }, b); el("path", { d: `M${-h} ${size * .3}H${h}` }, b);
      if (it.el.dataset.video === "1") el("path", { class: "tri", d: `M${-size * .13} ${size * .46}l${size * .32} ${size * .18}l${-size * .32} ${size * .18}z` }, b);
      el("rect", { class: "hit", x: -gap / 2, y: -1, width: gap, height: size + 2 }, b); el("title", {}, b).textContent = `${it.name}, ${it.when}`;
      b.onclick = () => select(it);
    }
    // arm: carriage on a rail behind the belt, two links, a gripper that always hangs straight down
    const link = (a, b) => { const n = el("g", {}, back); el("path", { class: "arm-y", d: `M0 ${-a}L${L} ${-b}V${b}L0 ${a}z` }, n); el("path", { class: "arm-d", d: `M0 ${a * .35}L${L} ${b * .35}V${b}L0 ${a}z` }, n); return n; };
    const joint = (r) => { const n = el("g", {}, back); el("circle", { r, class: "arm-y" }, n); el("circle", { r: r * .62, class: "arm-k" }, n); el("circle", { r: r * .2, class: "arm-s" }, n); return n; };
    const S = beltY - L * .62, base = el("g", {}, back);
    el("path", { class: "arm-k", d: `M${-46 * g} ${beltY}l${8 * g} ${-26 * g}h${76 * g}l${8 * g} ${26 * g}z` }, base); el("path", { class: "arm-d", d: `M${-30 * g} ${beltY - 26 * g}L${-22 * g} ${S}h${44 * g}L${30 * g} ${beltY - 26 * g}z` }, base); el("path", { class: "arm-y", d: `M${-30 * g} ${beltY - 26 * g}L${-22 * g} ${S}h${26 * g}L${4 * g} ${beltY - 26 * g}z` }, base);
    const cable = el("path", { class: "cable" }, back), upper = link(20 * g, 15 * g), fore = link(16 * g, 10 * g), j1 = joint(27 * g), j2 = joint(21 * g), j3 = joint(14 * g), hand = el("g");
    const drop = 34 * g + 8, w = size / 2 + 2;
    el("rect", { x: -6 * g, y: 0, width: 12 * g, height: drop - 11, class: "arm-s" }, hand); el("rect", { x: -w - 3, y: drop - 13, width: 2 * w + 6, height: 8, rx: 2, class: "arm-k" }, hand);
    const fl = el("rect", { y: drop - 7, width: 5, height: size * .5 + 7, rx: 1.5, class: "arm-k" }, hand), fr = el("rect", { y: drop - 7, width: 5, height: size * .5 + 7, rx: 1.5, class: "arm-k" }, hand);
    svg.append(hand); // the fingers close in front of the boxes
    let p = { x: right + L * .25, y: beltY - L * .9, grip: 1 }, held = null, frame = 0;
    const draw = () => {
      // Far left the arm stretches low, clear of the headline; near today it can stand tall.
      const t = Math.max(0, Math.min(1, ((p.x - pad) / (right - pad) - .45) / .55)), bx = p.x + L * (1.88 - t * t * (3 - 2 * t)), wx = p.x, wy = p.y - drop;
      const dx = wx - bx, dy = wy - S, d = Math.min(Math.hypot(dx, dy), 2 * L - 1), a = Math.atan2(dy, dx), k = Math.acos(d / (2 * L));
      const t1 = a + k, ex = bx + L * Math.cos(t1), ey = S + L * Math.sin(t1), t2 = Math.atan2(wy - ey, wx - ex), deg = 180 / Math.PI;
      base.setAttribute("transform", `translate(${bx} 0)`); upper.setAttribute("transform", `translate(${bx} ${S}) rotate(${t1 * deg})`); fore.setAttribute("transform", `translate(${ex} ${ey}) rotate(${t2 * deg})`);
      j1.setAttribute("transform", `translate(${bx} ${S})`); j2.setAttribute("transform", `translate(${ex} ${ey})`); j3.setAttribute("transform", `translate(${wx} ${wy})`); hand.setAttribute("transform", `translate(${wx} ${wy})`);
      cable.setAttribute("d", `M${bx + 14 * g} ${S - 10 * g}Q${ex + 46 * g} ${ey - 34 * g} ${ex - 6 * g} ${ey - 18 * g}`);
      fl.setAttribute("x", -w - 3 - p.grip * 5); fr.setAttribute("x", w - 2 + p.grip * 5);
      if (held) held.box.setAttribute("transform", `translate(${p.x} ${p.y})`);
    };
    const lift = Math.min(46, L * .3), ease = (t) => (t < .5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2);
    const release = () => { if (held) { held.box.classList.remove("held"); held.box.setAttribute("transform", `translate(${held.x} ${held.y})`); held = null; } };
    const take = (it) => { held = it; it.box.classList.add("held"); boxes.append(it.box); };
    // The box being picked always sits on top of its day's pile, so nothing is left floating.
    const restack = (it) => {
      const same = items.filter((i) => i.box && i.age === it.age && i !== it).sort((a, b) => b.y - a.y);
      [...same, it].forEach((i, n) => { i.y = beltY - (n + 1) * (size + 1.5); if (i !== held) i.box.setAttribute("transform", `translate(${i.x} ${i.y})`); });
    };
    const path = (it) => { // [x, y, grip, ms, then]
      const legs = [], top = Math.min(...items.filter((i) => i.box).map((i) => i.y)) - 14;
      if (held) legs.push([held.x, held.y, 0, 220], [held.x, held.y, 1, 70, () => { release(); if (it.box) restack(it); }], [held.x, Math.min(top, held.y - 14), 1, 180]);
      if (!it.box) return [...legs, [pad + L * .2, beltY - L * .8, 1, 700]];
      const from = held ? held.x : p.x; if (held?.age !== it.age) restack(it);
      const y = beltY - items.filter((i) => i.box && i.age === it.age).length * (size + 1.5);
      legs.push([it.x, Math.min(top, y - 14), 1, 260 + Math.min(620, Math.abs(it.x - from) * .9)], [it.x, y, 1, 220], [it.x, y, 0, 80, () => take(it)], [it.x, y - lift, 0, 300]);
      return legs;
    };
    draw();
    return {
      reach(it, still = calm.matches) {
        if (held === it && !frame) return; cancelAnimationFrame(frame); frame = 0;
        if (still) { release(); if (it.box) { restack(it); take(it); p = { x: it.x, y: it.y - lift, grip: 0 }; } return draw(); }
        const legs = path(it); let i = 0, from = { ...p }, t0 = performance.now();
        const tick = (t) => {
          const [x, y, grip, ms, then] = legs[i], k = Math.max(0, Math.min(1, (t - t0) / ms)), e = ease(k);
          p = { x: from.x + (x - from.x) * e, y: from.y + (y - from.y) * e, grip: from.grip + (grip - from.grip) * e }; draw();
          if (k === 1) { then?.(); from = { ...p }; t0 = t; i++; }
          frame = i < legs.length ? requestAnimationFrame(tick) : 0;
        };
        frame = requestAnimationFrame(tick);
      },
    };
  }
  // The list starts at twelve. Asking for anything further down opens the rest.
  const late = items.slice(12), all = document.createElement("button");
  if (late.length) {
    late.forEach((i) => i.el.classList.add("late")); all.type = "button"; all.className = "more"; all.textContent = `Show all ${items.length} launches`;
    all.onclick = () => { openAll(); $("summary", late[0].el).focus({ preventScroll: true }); }; $("#list").after(all);
  }
  function openAll() { late.forEach((i) => i.el.classList.remove("late")); all.remove(); }
  const asked = items.find((i) => "#" + i.el.id === location.hash);
  arm = build(); select(asked || items.find((i) => i.el.dataset.video === "1") || items[0], { open: !!asked });
  let width = innerWidth, wait;
  addEventListener("resize", () => { if (innerWidth === width) return; width = innerWidth; clearTimeout(wait); wait = setTimeout(() => { const it = now; arm = build(); select(it); arm.reach(it, true); }, 150); });
})();
