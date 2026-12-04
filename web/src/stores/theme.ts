import { defineStore } from "pinia";
import { computed, ref } from "vue";

export const THEME_KEY = "monkeyhub-theme";

export type ThemeMode = "light" | "dark";

export function readStoredTheme(): ThemeMode {
  try {
    return localStorage.getItem(THEME_KEY) === "dark" ? "dark" : "light";
  } catch {
    return "light";
  }
}

/** Apply a theme to the document shell. Also mirrors `html.dark` for Element Plus. */
export function applyTheme(mode: ThemeMode) {
  const root = document.documentElement;
  root.dataset.theme = mode;
  root.classList.toggle("dark", mode === "dark");
  root.style.colorScheme = mode;
}

let switchTimer: number | undefined;

export const useThemeStore = defineStore("theme", () => {
  const mode = ref<ThemeMode>(readStoredTheme());
  const isDark = computed(() => mode.value === "dark");

  // eslint-disable-next-line no-unused-expressions
  applyTheme(mode.value);

  function setTheme(next: ThemeMode) {
    if (next === mode.value) return;
    // Crossfade paint properties only for the duration of the switch.
    if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      document.documentElement.classList.add("theme-switching");
      if (switchTimer) window.clearTimeout(switchTimer);
      switchTimer = window.setTimeout(() => {
        document.documentElement.classList.remove("theme-switching");
      }, 260);
    }
    mode.value = next;
    applyTheme(next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // storage may be unavailable in hardened intranet browsers
    }
  }

  function toggleTheme() {
    setTheme(isDark.value ? "light" : "dark");
  }

  return { mode, isDark, setTheme, toggleTheme };
});
