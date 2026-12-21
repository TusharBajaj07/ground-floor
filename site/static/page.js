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

  let widgets;
  const load = () => widgets ??= new Promise((ok, no) => {
    const s = document.createElement("script"); s.src = "https://platform.twitter.com/widgets.js"; s.async = true;
    s.onload = () => window.twttr.ready(ok); s.onerror = no; document.head.append(s);
  });
  document.addEventListener("click", async (e) => {
    const b = e.target.closest(".play"); if (!b) return;
    b.disabled = true; b.textContent = "Loading the post";
    const box = document.createElement("div"); box.className = "post"; b.after(box);
    try {
      const t = await load(), el = await t.widgets.createTweet(b.dataset.id, box, { dnt: true, conversation: "none" });
      if (!el) throw 0; b.remove();
    } catch { b.remove(); box.innerHTML = ""; const a = document.createElement("a"); a.href = b.dataset.url; a.textContent = "The post could not load here. Open it on X"; box.append(a); }
  });
})();
