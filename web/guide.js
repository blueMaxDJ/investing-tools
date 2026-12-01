"use strict";
const DOCS = {
  quant_strategy_plan: "The Strategy",
  options_strategies: "Options Explained",
  options_framework: "Options Framework",
};
(async () => {
  const el = document.getElementById("doc");
  const name = new URLSearchParams(location.search).get("doc");
  if (!DOCS[name]) { el.innerHTML = '<p>Guide not found. <a href="./#guides">See all guides</a>.</p>'; return; }
  document.title = DOCS[name];
  try {
    const r = await fetch("docs/" + name + ".md");
    if (!r.ok) throw new Error(r.status);
    el.innerHTML = DOMPurify.sanitize(marked.parse(await r.text()));
    // links between guides: foo.md → guide.html?doc=foo
    el.querySelectorAll("a[href]").forEach((a) => {
      const m = a.getAttribute("href").match(/(?:^|\/)([a-z_]+)\.md(#.*)?$/);
      if (m && DOCS[m[1]]) a.setAttribute("href", "guide.html?doc=" + m[1] + (m[2] || ""));
    });
    el.querySelectorAll("table").forEach((t) => {
      const w = document.createElement("div"); w.className = "table-wrap";
      t.replaceWith(w); w.appendChild(t);
    });
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  } catch (e) {
    el.textContent = "Couldn't load this guide (" + e.message + ").";
  }
})();
