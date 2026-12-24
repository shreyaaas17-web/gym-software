/* Shell: shows each signed-in role only the menu links that apply to it. */
(() => {
  const set = (role) => { document.body.dataset.role = role || ""; document.body.dataset.auth = role ? "1" : ""; };
  const base = renderNav;
  renderNav = function () {
    base();
    if (!store.access) return set("");
    api("/auth/me", { auth: true }).then((u) => set(u.role)).catch(() => set(""));
  };
  renderNav();
})();
