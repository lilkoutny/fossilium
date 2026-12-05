// Paths are rendered as real links, so language selection works without JavaScript.
// Keep a profile, a reference or a section open when changing language.
(() => {
  const menu = document.querySelector("details.languages");
  if (!menu) return;
  const links = [...menu.querySelectorAll("a")];
  const paths = links.map(link => link.getAttribute("href"));
  function updateLinks() {
    for (const [i, link] of links.entries()) {
      const target = new URL(paths[i], location.href);
      const id = new URLSearchParams(location.search).get("dino");
      if (id && /^[a-z0-9-]+$/.test(id)) target.searchParams.set("dino", id);
      if (!id) target.hash = location.hash;
      link.href = target.pathname + target.search + target.hash;
    }
  }
  menu.addEventListener("toggle", () => { if (menu.open) updateLinks(); });
  menu.addEventListener("click", event => {
    const link = event.target.closest("a");
    if (!link) return;
    updateLinks();
    if (link.hasAttribute("aria-current")) {
      event.preventDefault();
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  document.addEventListener("pointerdown", event => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener("focusin", event => {
    if (menu.open && !menu.contains(event.target)) menu.open = false;
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && menu.open) {
      menu.open = false;
      menu.querySelector("summary").focus();
    }
  });
  window.addEventListener("pageshow", () => { menu.open = false; });
})();
