// The page works without this file. It adds tabs, the week or month switch, the India filter, shorter lists and X posts.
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

  const DAYS = { week: 7, month: 30 }, NAME = { week: "This week", month: "This month" };
  const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
  const short = (t, n = 64) => (t.length > n ? t.slice(0, n).replace(/\s+\S*$/, "") + "…" : t);

  for (const root of $$(".news")) {
    const parts = $$(".part", root), bar = $(".bar", root), india = $(".india input", bar);
    const overview = $(".overview", root), period = $(".period", root), from = root.dataset.week;
    let view = new URLSearchParams(location.search).get("view") === "month" ? "month" : "week";
    const opened = new Set(), more = new Map(); // lists shown in full, and their "Show all" buttons

    // Tabs, made from the parts already on the page
    const tabs = parts.map((part) => {
      const b = document.createElement("button"), n = document.createElement("small");
      b.type = "button"; b.role = "tab"; b.id = part.id + "-tab"; b.textContent = $("h3", part).textContent; b.append(n);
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

    // This week or this month
    const pick = document.createElement("div");
    pick.className = "view"; pick.setAttribute("role", "group"); pick.setAttribute("aria-label", "Period");
    const views = Object.keys(DAYS).map((k) => {
      const b = document.createElement("button"); b.type = "button"; b.textContent = NAME[k];
      b.onclick = () => {
        view = k; const u = new URL(location.href);
        if (k === "month") u.searchParams.set("view", k); else u.searchParams.delete("view");
        history.replaceState(null, "", u); apply();
      };
      pick.append(b); return b;
    });
    $(".tools", bar).prepend(pick);
    $$(".empty", root).forEach((e) => e.remove());
    const empties = parts.map((part) => { const p = document.createElement("p"); p.className = "empty"; part.append(p); return p; });

    // One pass decides every row: the period, the India filter, then the "Show all" cut
    function apply() {
      views.forEach((b, i) => b.setAttribute("aria-pressed", Object.keys(DAYS)[i] === view));
      const seen = {};
      parts.forEach((part, i) => {
        const rows = [];
        for (const ul of $$(".list", part)) {
          if (ul.dataset.view) ul.hidden = ul.dataset.view !== view;
          if (ul.hidden) continue;
          const kept = [...ul.children].filter((li) => {
            const ok = (view === "month" || !li.dataset.day || li.dataset.day >= from) && !(india?.checked && li.dataset.india === "0");
            li.hidden = !ok; return ok;
          });
          const cut = +ul.dataset.cut || Infinity, cutting = kept.length > cut && !opened.has(ul);
          if (cutting) kept.slice(cut).forEach((li) => (li.hidden = true));
          let b = more.get(ul);
          if (!b && ul.dataset.cut) {
            b = document.createElement("button"); b.type = "button"; b.className = "show"; more.set(ul, b); ul.after(b);
            b.onclick = () => { opened.add(ul); apply(); $("summary, a", [...ul.children].filter((li) => !li.hidden)[cut])?.focus({ preventScroll: true }); };
          }
          if (b) { b.hidden = !cutting; b.textContent = `Show all ${kept.length}`; }
          rows.push(...kept);
        }
        $("small", tabs[i]).textContent = rows.length;
        empties[i].hidden = rows.length > 0; empties[i].textContent = `${part.dataset.empty} in the last ${DAYS[view]} days.`;
        seen[part.id.slice(root.id.length + 1)] = { part, rows };
      });
      period.textContent = `Last ${DAYS[view]} days`;
      summarise(seen);
    }

    // The period in one sentence, with links to the tabs
    function summarise(seen) {
      const link = (key, text) => { const a = document.createElement("a"); a.href = "#" + seen[key].part.id; a.textContent = text; return a; };
      const bold = (text) => { const b = document.createElement("b"); b.textContent = text; return b; };
      const out = [bold(`${NAME[view]}${india?.checked ? ", India only" : ""}: `)];
      const n = (key) => seen[key]?.rows.length || 0;
      if (seen.launched) out.push(link("launched", plural(n("launched"), "launch", "launches")));
      if (seen.raised) out.push(seen.launched ? " and " : "", link("raised", plural(n("raised"), "funding round")));
      out.push(". ");
      const big = [...(seen.raised?.rows || [])].sort((a, b) => b.dataset.usd - a.dataset.usd)[0];
      if (big && +big.dataset.usd) out.push("Biggest round: ", $("strong", big).textContent, `, ${$(".fact b", big).textContent}. `);
      const top = seen.papers?.rows[0];
      if (top) { const t = short($("strong", top).textContent.replace(/\.$/, "")); out.push("Most-voted paper: ", link("papers", t), t.endsWith("…") ? "" : "."); }
      overview.replaceChildren(...out); overview.hidden = false;
    }
    overview.addEventListener("click", (e) => {
      const a = e.target.closest("a"); if (!a) return;
      e.preventDefault(); const t = tabs[parts.indexOf(document.getElementById(a.hash.slice(1)))]; t.click(); t.focus();
    });
    if (india) india.onchange = apply;

    // A link to one company opens its list, in the period that holds it
    const asked = location.hash.startsWith("#l-") && document.getElementById(location.hash.slice(1));
    const home = asked && root.contains(asked) && asked.closest(".part");
    if (home && asked.dataset.day < from) view = "month";
    if (home) opened.add(asked.closest(".list"));
    bar.hidden = false; show(home || parts.find((x) => "#" + x.id === location.hash) || parts[0]); apply();
    if (home) { $("details", asked).open = true; asked.scrollIntoView(); }
  }
})();
