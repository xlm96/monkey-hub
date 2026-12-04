<template>
  <div class="mh-page-intro">
    <p v-if="description || $slots.description" class="mh-page-desc">
      <slot name="description">{{ description }}</slot>
    </p>
    <span v-else />
    <div v-if="$slots.default" class="mh-page-actions">
      <slot />
    </div>
  </div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ description?: string }>(), {
  description: "",
});
</script>
