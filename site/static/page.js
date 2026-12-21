// The page works without this file. It adds tabs, the two-pane reader, filters and X posts.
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

  const wide = matchMedia("(min-width: 62rem)");
  $$(".news").forEach(reader);

  function reader(root) {
    // Tabs, made from the parts already on the page
    const parts = $$(".part", root), bar = $(".bar", root), filters = $(".filters", root);
    const tabs = parts.map((part) => {
      const b = document.createElement("button"), n = document.createElement("small");
      b.type = "button"; b.role = "tab"; b.id = part.id + "-tab"; b.textContent = $("h3", part).textContent; n.textContent = part.dataset.count;
      b.setAttribute("aria-controls", part.id); part.setAttribute("role", "tabpanel"); part.setAttribute("aria-labelledby", b.id);
      b.append(n); b.onclick = () => { show(part); history.replaceState(null, "", "#" + part.id); }; $(".tabs", bar).append(b);
      return b;
    });
    function show(part) {
      parts.forEach((x, i) => { x.hidden = x !== part; tabs[i].setAttribute("aria-selected", x === part); tabs[i].tabIndex = x === part ? 0 : -1; });
      filters.style.visibility = part === parts[0] ? "" : "hidden";
    }
    $(".tabs", bar).addEventListener("keydown", (e) => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!d) return;
      const t = tabs[(tabs.indexOf(document.activeElement) + d + tabs.length) % tabs.length]; t.click(); t.focus();
    });
    bar.hidden = false; show(parts[0]);

    // List on the left, story on the right. On a phone the story opens in place.
    const items = $$(".launch", root).map((el) => ({ el, details: $("details", el), detail: $(".detail", el) })), pane = $(".pane", root);
    let now = null;
    const shown = () => items.filter((i) => !i.el.hidden);
    function select(it, { open = false, link = false } = {}) {
      if (it.el.classList.contains("late")) openAll();
      if (now && now !== it) { now.details.append(now.detail); now.details.open = false; now.el.removeAttribute("aria-current"); }
      now = it; it.el.setAttribute("aria-current", "true"); pane.hidden = !wide.matches;
      if (wide.matches) { it.details.open = false; pane.replaceChildren(it.detail); pane.scrollTop = 0; } else { it.details.append(it.detail); if (open) it.details.open = true; }
      if (link) history.replaceState(null, "", "#" + it.el.id);
    }
    for (const it of items) $("summary", it.el).addEventListener("click", (e) => {
      if (wide.matches) { e.preventDefault(); select(it, { link: true }); }
      else if (!it.details.open) { e.preventDefault(); const y = it.el.getBoundingClientRect().top; select(it, { open: true, link: true }); scrollBy({ top: it.el.getBoundingClientRect().top - y, behavior: "instant" }); }
    });
    $(".list", root).addEventListener("keydown", (e) => {
      const d = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (!d || !wide.matches) return;
      e.preventDefault(); const s = shown(), n = s[s.findIndex((i) => i.el.contains(document.activeElement)) + d];
      if (n) { select(n, { link: true }); $("summary", n.el).focus(); }
    });

    const on = {};
    for (const b of $$("[data-filter]", filters)) b.onclick = () => {
      const k = b.dataset.filter; on[k] = !on[k]; b.setAttribute("aria-pressed", on[k]); openAll();
      for (const i of items) i.el.hidden = Object.keys(on).some((f) => on[f] && i.el.dataset[f] !== "1");
      const s = shown(); $(".none", root).hidden = s.length > 0; $(".panes", root).hidden = !s.length; if (s.length && !s.includes(now)) select(s[0]);
    };

    // The list starts at twelve
    const late = items.slice(12), all = document.createElement("button");
    if (late.length) {
      late.forEach((i) => i.el.classList.add("late")); all.type = "button"; all.className = "more"; all.textContent = `Show all ${items.length} launches`;
      all.onclick = () => { openAll(); $("summary", late[0].el).focus({ preventScroll: true }); }; $(".list", root).after(all);
    }
    function openAll() { late.forEach((i) => i.el.classList.remove("late")); all.remove(); }

    const part = parts.find((x) => "#" + x.id === location.hash), asked = items.find((i) => "#" + i.el.id === location.hash);
    if (part) { show(part); root.scrollIntoView(); }
    if (items.length) select(asked || items.find((i) => i.el.dataset.video === "1") || items[0], { open: !!asked });
    if (asked) asked.el.scrollIntoView();
    wide.addEventListener("change", () => now && select(now));
  }
})();
