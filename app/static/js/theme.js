/* Theme Management (Light, Dark, System) without Flash */
(function () {
  const STORAGE_KEY = "agrimandi_theme";

  function resolveTheme(choice) {
    if (choice === "system") {
      return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
    }
    return choice === "dark" ? "dark" : "light";
  }

  function applyTheme(choice, persist = true) {
    const chosen = choice || localStorage.getItem(STORAGE_KEY) || "light";
    const effective = resolveTheme(chosen);
    document.documentElement.setAttribute("data-theme", effective);
    document.documentElement.setAttribute("data-bs-theme", effective);
    if (persist) {
      localStorage.setItem(STORAGE_KEY, chosen);
    }
    document.querySelectorAll("[data-theme-icon]").forEach((el) => {
      el.className = effective === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
    });
    window.dispatchEvent(new CustomEvent("agrimandi:theme-changed", { detail: { theme: effective, choice: chosen } }));
  }

  window.AgriTheme = {
    apply: applyTheme,
    getEffective: () => document.documentElement.getAttribute("data-theme") || "light",
    toggle: () => {
      const cur = document.documentElement.getAttribute("data-theme") || "light";
      applyTheme(cur === "dark" ? "light" : "dark", true);
    },
  };

  document.addEventListener("DOMContentLoaded", () => {
    applyTheme(localStorage.getItem(STORAGE_KEY) || document.documentElement.getAttribute("data-user-theme") || "light", false);
    document.querySelectorAll("[data-theme-toggle]").forEach((btn) => {
      btn.addEventListener("click", () => window.AgriTheme.toggle());
    });
  });
})();
