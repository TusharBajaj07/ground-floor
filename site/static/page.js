// The page works without this file. It adds tabs, the India filter, shorter lists and X posts.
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
    b.disabled = true; $("span", b).textContent = "Loading the post";
    const late = setTimeout(() => { b.remove(); f.remove(); frames.delete(f); a.textContent = "The post could not load here. Open it on X"; }, 10000);
    frames.set(f, () => { clearTimeout(late); b.remove(); box.parentElement.querySelector("blockquote")?.remove(); });
    box.append(f, a); b.after(box);
  });

  for (const root of $$(".news")) {
    // Tabs, made from the parts already on the page
    const parts = $$(".part", root), bar = $(".bar", root), india = $(".india input", bar);
    const tabs = parts.map((part) => {
      const b = document.createElement("button"), n = document.createElement("small");
      b.type = "button"; b.role = "tab"; b.id = part.id + "-tab"; b.textContent = $("h3", part).textContent; n.textContent = part.dataset.count; b.append(n);
      b.setAttribute("aria-controls", part.id); part.setAttribute("role", "tabpanel"); part.setAttribute("aria-labelledby", b.id);
      b.onclick = () => { show(part); history.replaceState(null, "", "#" + part.id); }; $(".tabs", bar).append(b);
      return b;
    });
    function show(part) {
      parts.forEach((x, i) => { x.hidden = x !== part; tabs[i].setAttribute("aria-selected", x === part); tabs[i].tabIndex = x === part ? 0 : -1; });
      if (india) india.parentElement.style.visibility = $("[data-india]", part) ? "" : "hidden";
    }
    $(".tabs", bar).addEventListener("keydown", (e) => {
      const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (!d) return;
      const t = tabs[(tabs.indexOf(document.activeElement) + d + tabs.length) % tabs.length]; t.click(); t.focus();
    });
    bar.hidden = false; show(parts.find((x) => "#" + x.id === location.hash) || parts[0]);

    // Long lists start short; a link to one company, or the India filter, opens them
    const openers = [];
    for (const ul of $$("[data-cut]", root)) {
      const rest = [...ul.children].slice(+ul.dataset.cut), b = document.createElement("button"); if (!rest.length) continue;
      const open = () => { rest.forEach((x) => (x.hidden = false)); b.remove(); };
      rest.forEach((x) => (x.hidden = true)); b.type = "button"; b.className = "show"; b.textContent = `Show all ${ul.children.length}`;
      b.onclick = () => { open(); $("summary, a", rest[0])?.focus({ preventScroll: true }); }; ul.after(b); openers.push(open);
    }
    if (india) india.onchange = () => {
      openers.forEach((f) => f());
      for (const x of $$("[data-india]", root)) x.hidden = india.checked && x.dataset.india !== "1";
      parts.forEach((x, i) => { if ($("[data-india]", x)) $("small", tabs[i]).textContent = india.checked ? $$('[data-india="1"]', x).length : x.dataset.count; });
    };
    const asked = location.hash.startsWith("#l-") && document.getElementById(location.hash.slice(1));
    if (asked && root.contains(asked)) { openers.forEach((f) => f()); $("details", asked).open = true; asked.scrollIntoView(); }
  }
})();
