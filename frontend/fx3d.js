/* IMPULSO 3D scene controller — mature strength gym aesthetic.
   Zero snow, zero confetti, zero neon, zero primitive shapes.
   Uses addEventListener for the 3D toggle (no inline onclick).
   Poster image shows first; GLB scene loads lazily via Vite bundle (frontend/dist3d/) when available. */
(() => {
  const STORAGE_KEY = "impulso_3d_enabled";
  const reducedMotion = () =>
    Boolean(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  function readEnabled() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (saved === "0") return false;
      if (saved === "1") return true;
    } catch {
      /* ignore storage errors */
    }
    return !reducedMotion();
  }

  let enabled = readEnabled();

  function updateToggleUI() {
    document.querySelectorAll("[data-fx-toggle]").forEach((btn) => {
      btn.setAttribute("aria-pressed", String(enabled));
      const label = btn.querySelector("span");
      if (label) label.textContent = enabled ? "3D view: on" : "3D view: off";
    });
    document.documentElement.dataset.imp3d = enabled ? "on" : "off";
  }

  function setEnabled(next) {
    enabled = Boolean(next);
    try {
      localStorage.setItem(STORAGE_KEY, enabled ? "1" : "0");
    } catch {
      /* ignore storage errors */
    }
    updateToggleUI();
    window.dispatchEvent(new CustomEvent("impulso:3d-toggle", { detail: { enabled } }));
  }

  function bindScrollParallax() {
    if (reducedMotion()) return;
    let ticking = false;
    const onScroll = () => {
      if (ticking || !enabled) return;
      ticking = true;
      window.requestAnimationFrame(() => {
        const hero = document.querySelector(".imp-hero");
        if (hero) {
          const rect = hero.getBoundingClientRect();
          const progress = Math.max(0, Math.min(1, -rect.top / Math.max(1, rect.height)));
          hero.style.setProperty("--hero-scroll", progress.toFixed(4));
        }
        ticking = false;
      });
    };
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  function init() {
    updateToggleUI();
    document.querySelectorAll("[data-fx-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => setEnabled(!enabled));
    });
    bindScrollParallax();
  }

  window.IMPULSO3D = {
    isEnabled: () => enabled,
    toggleFX: () => setEnabled(!enabled),
    copyCode: async (code, button) => {
      try {
        await navigator.clipboard.writeText(String(code || ""));
        if (button) {
          const prev = button.textContent;
          button.textContent = "Copied";
          setTimeout(() => { button.textContent = prev; }, 1600);
        }
      } catch {
        if (typeof window.toast === "function") window.toast("Copy failed — select the code manually", true);
      }
    },
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
