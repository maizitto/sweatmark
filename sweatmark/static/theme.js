// Light or dark chosen in Settings; without a choice the page follows the system.
// Loaded synchronously before the stylesheet paints so the page never flashes the other theme.
// Only the theme choice ("sweatmark-theme") is stored here; storage failures are tolerated.
"use strict";
(function () {
  const KEY = "sweatmark-theme";
  const LIGHT_COLOR = "#ffffff";
  const DARK_COLOR = "#0e0e0e";
  const media = window.matchMedia("(prefers-color-scheme: dark)");

  function updateThemeColor(theme) {
    const lightMeta = document.querySelector('meta[name="theme-color"][media*="light"]');
    const darkMeta = document.querySelector('meta[name="theme-color"][media*="dark"]');
    if (!lightMeta || !darkMeta) return;
    if (theme === "dark") {
      lightMeta.content = DARK_COLOR;
      darkMeta.content = DARK_COLOR;
    } else if (theme === "light") {
      lightMeta.content = LIGHT_COLOR;
      darkMeta.content = LIGHT_COLOR;
    } else {
      lightMeta.content = LIGHT_COLOR;
      darkMeta.content = DARK_COLOR;
    }
  }

  function effectiveTheme(theme) {
    return theme === "light" || theme === "dark" ? theme : (media.matches ? "dark" : "light");
  }

  window.sweatmarkTheme = {
    get() {
      try {
        const theme = localStorage.getItem(KEY);
        return theme === "light" || theme === "dark" ? theme : "";
      } catch {
        return "";  // storage blocked: follow the system
      }
    },
    resolved() {
      return effectiveTheme(this.get());
    },
    set(theme) {
      const value = theme === "light" || theme === "dark" ? theme : "";
      try {
        if (value) localStorage.setItem(KEY, value);
        else localStorage.removeItem(KEY);
      } catch { /* storage blocked */ }
      if (value) document.documentElement.dataset.theme = value;
      else delete document.documentElement.dataset.theme;
      updateThemeColor(value);
      window.dispatchEvent(new CustomEvent("sweatmark-theme-change", { detail: { theme: value, resolved: effectiveTheme(value) } }));
    },
  };

  window.sweatmarkTheme.set(window.sweatmarkTheme.get());

  if (media.addEventListener) {
    media.addEventListener("change", () => {
      if (!window.sweatmarkTheme.get()) {
        updateThemeColor("");
        window.dispatchEvent(new CustomEvent("sweatmark-theme-change", { detail: { theme: "", resolved: media.matches ? "dark" : "light" } }));
      }
    });
  }
})();
