// Small helpers shared by the pages.
(function () {
  async function getJSON(url) {
    const response = await fetch(url);
    if (!response.ok) throw new Error("The server answered " + response.status + " for " + url);
    return response.json();
  }

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(attrs || {})) node.setAttribute(name, value);
    for (const child of children || []) node.append(child);
    return node;
  }

  globalThis.KaraokeCommon = { getJSON, el };
})();
