// Filters, and loading an X post only when someone asks for it.
(() => {
  const india = document.getElementById("india"), topic = document.getElementById("topic");
  const items = [...document.querySelectorAll("[data-topics]")];
  const read = () => { const q = new URLSearchParams(location.hash.slice(1)); return { india: q.get("india") === "1", topic: q.get("topic") || "" }; };
  const apply = ({ india: onlyIndia, topic: t }) => {
    if (india) india.setAttribute("aria-pressed", onlyIndia);
    if (topic) topic.value = t;
    for (const el of items) el.hidden = (onlyIndia && el.dataset.india !== "1") || (t && !el.dataset.topics.split("|").includes(t));
    for (const day of document.querySelectorAll(".day")) day.hidden = !day.querySelector("[data-topics]:not([hidden])");
    for (const s of document.querySelectorAll("section[data-list]")) {
      const none = !s.querySelector("[data-topics]:not([hidden])"), note = s.querySelector(".nomatch");
      if (note) note.hidden = !none || !s.querySelector("[data-topics]");
    }
  };
  const save = (s) => { const q = new URLSearchParams(); if (s.india) q.set("india", "1"); if (s.topic) q.set("topic", s.topic); history.replaceState(null, "", "#" + q); apply(s); };
  india?.addEventListener("click", () => save({ india: india.getAttribute("aria-pressed") !== "true", topic: topic?.value || "" }));
  topic?.addEventListener("change", () => save({ india: india?.getAttribute("aria-pressed") === "true", topic: topic.value }));
  if (/india=|topic=/.test(location.hash)) apply(read());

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
    b.disabled = true; b.textContent = "Loading the post";
    const late = setTimeout(() => { b.remove(); f.remove(); frames.delete(f); a.textContent = "The post could not load here. Open it on X"; }, 10000);
    frames.set(f, () => { clearTimeout(late); b.remove(); });
    box.append(f, a); b.after(box);
  });
})();
