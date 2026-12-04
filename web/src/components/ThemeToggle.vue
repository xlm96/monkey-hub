<template>
  <button
    type="button"
    class="mh-icon-toggle"
    :title="theme.isDark ? '切换至日间模式' : '切换至夜间模式'"
    :aria-label="theme.isDark ? '切换至日间模式' : '切换至夜间模式'"
    :aria-pressed="theme.isDark"
    @click="theme.toggleTheme()"
  >
    <svg
      v-if="theme.isDark"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <circle cx="8" cy="8" r="3" stroke="currentColor" stroke-width="1.4" />
      <path
        d="M8 2V3.3M8 12.7V14M2 8H3.3M12.7 8H14M3.8 3.8L4.7 4.7M11.3 11.3L12.2 12.2M12.2 3.8L11.3 4.7M4.7 11.3L3.8 12.2"
        stroke="currentColor"
        stroke-width="1.35"
        stroke-linecap="round"
      />
    </svg>
    <svg v-else viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M12.5 9.8A4.8 4.8 0 0 1 6.2 3.5a5 5 0 1 0 6.3 6.3Z"
        stroke="currentColor"
        stroke-width="1.4"
        stroke-linejoin="round"
      />
    </svg>
  </button>
</template>

<script setup lang="ts">
import { useThemeStore } from "@/stores/theme";

const theme = useThemeStore();
</script>
