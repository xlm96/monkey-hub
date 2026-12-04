<template>
  <span class="mh-stamp" :class="[`is-${variant}`, { 'is-lg': size === 'lg' }]">
    <span
      v-if="showPulse"
      class="mh-dot is-sm pulse"
      :class="dotClass"
      aria-hidden="true"
    />
    {{ text }}
  </span>
</template>

<script setup lang="ts">
import { computed } from "vue";

export type StampVariant =
  | "ok"
  | "dispatch"
  | "warn"
  | "crit"
  | "offline"
  | "neutral";

export type StatusStampSize = "sm" | "lg";

const props = withDefaults(
  defineProps<{
    status?: string;
    label?: string;
    variant?: StampVariant;
    pulse?: boolean;
    size?: StatusStampSize;
  }>(),
  {
    status: "",
    label: "",
    variant: undefined,
    pulse: undefined,
    size: "sm",
  }
);

const VARIANT_MAP: Record<string, StampVariant> = {
  ONLINE: "ok",
  IDLE: "ok",
  COMPLETED: "ok",
  SENT: "ok",
  SUCCESS: "ok",
  RUNNING: "dispatch",
  BUSY: "dispatch",
  DISPATCHING: "dispatch",
  PREPARING: "dispatch",
  PENDING: "dispatch",
  QUEUED: "dispatch",
  STOPPING: "warn",
  STOPPED: "warn",
  PARTIAL_FAILED: "warn",
  UNAUTHORIZED: "warn",
  WARNING: "warn",
  ANR: "warn",
  FAILED: "crit",
  ERROR: "crit",
  CRASH: "crit",
  JAVA_CRASH: "crit",
  NATIVE_CRASH: "crit",
  OFFLINE: "offline",
  UNKNOWN: "neutral",
};

const LIVE = new Set([
  "RUNNING",
  "BUSY",
  "DISPATCHING",
  "PREPARING",
  "PENDING",
]);

const variant = computed<StampVariant>(
  () => props.variant ?? VARIANT_MAP[(props.status || "").toUpperCase()] ?? "neutral"
);

const text = computed(() => props.label || props.status || "UNKNOWN");

const showPulse = computed(() =>
  props.pulse === undefined ? LIVE.has((props.status || "").toUpperCase()) : props.pulse
);

const dotClass = computed(() => {
  if (variant.value === "neutral") return "is-offline";
  return `is-${variant.value}`;
});
</script>
