<template>
  <svg
    class="mh-nav-ico"
    viewBox="0 0 16 16"
    fill="none"
    aria-hidden="true"
  >
    <template v-if="name === 'dashboard'">
      <path d="M2 5H14M2 11H14" stroke="currentColor" stroke-width="1.3" />
      <circle cx="5.5" cy="5" r="1.7" fill="var(--shell)" stroke="currentColor" stroke-width="1.3" />
      <circle cx="10.5" cy="11" r="1.7" fill="var(--shell)" stroke="currentColor" stroke-width="1.3" />
    </template>
    <template v-else-if="name === 'devices'">
      <rect x="4" y="2" width="8" height="12" rx="1.4" stroke="currentColor" stroke-width="1.3" />
      <path d="M7 11.5H9" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
    </template>
    <template v-else-if="name === 'tasks'">
      <path
        d="M2.5 8.5H5L6.8 4L9.2 12L11 8.5H13.5"
        stroke="currentColor"
        stroke-width="1.3"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </template>
    <template v-else-if="name === 'create'">
      <path d="M8 3.2V12.8M3.2 8H12.8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
    </template>
    <template v-else-if="name === 'templates'">
      <rect x="3" y="2.5" width="10" height="11" rx="1.2" stroke="currentColor" stroke-width="1.3" />
      <path d="M5.5 6H10.5M5.5 9H9" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
    </template>
    <template v-else-if="name === 'schedules'">
      <circle cx="8" cy="8" r="5.5" stroke="currentColor" stroke-width="1.3" />
      <path d="M8 5V8.2L10.2 9.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
    </template>
    <template v-else-if="name === 'alerts'">
      <path
        d="M3.5 11.5H12.5L11.5 9.5V6.8C11.5 4.8 10 3.2 8 3.2C6 3.2 4.5 4.8 4.5 6.8V9.5L3.5 11.5Z"
        stroke="currentColor"
        stroke-width="1.3"
        stroke-linejoin="round"
      />
    </template>
    <template v-else-if="name === 'permissions'">
      <circle cx="8" cy="5.4" r="2.4" stroke="currentColor" stroke-width="1.3" />
      <path d="M3.5 13C4.2 10.8 5.9 9.7 8 9.7C10.1 9.7 11.8 10.8 12.5 13" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
    </template>
    <template v-else-if="name === 'collapse'">
      <path d="M9.5 4.5L6 8L9.5 11.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
    </template>
    <template v-else-if="name === 'expand'">
      <path d="M6.5 4.5L10 8L6.5 11.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
    </template>
  </svg>
</template>

<script setup lang="ts">
export type NavIconName =
  | "dashboard"
  | "devices"
  | "tasks"
  | "create"
  | "templates"
  | "schedules"
  | "alerts"
  | "permissions"
  | "collapse"
  | "expand";

defineProps<{ name: NavIconName }>();
</script>
