<template>
  <div class="mh-issue-expand">
    <div class="mh-issue-section">
      <div class="mh-issue-section-title">异常堆栈</div>
      <pre class="mh-trace mh-issue-trace">{{ issue.sample_stack_trace || "未上报堆栈" }}</pre>
    </div>
    <div v-if="issue.sample_screenshot_url" class="mh-issue-section">
      <div class="mh-issue-section-title">崩时现场截图</div>
      <img
        :src="`${issue.sample_screenshot_url}?token=${encodeURIComponent(token)}`"
        alt="crash screenshot"
        class="mh-issue-shot"
      />
    </div>
    <div class="mh-issue-section">
      <div class="mh-issue-section-title">Logcat 上下文</div>
      <pre class="mh-trace mh-issue-trace">{{ issue.sample_log_excerpt || "未上报 logcat 摘要" }}</pre>
    </div>
  </div>
</template>

<script setup lang="ts">
defineProps<{
  issue: Record<string, any>;
  token: string;
}>();
</script>

<style scoped>
.mh-issue-expand {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 10px 16px 14px;
}

.mh-issue-section-title {
  margin-bottom: 6px;
  font-size: 15.5px;
  font-weight: 700;
  color: var(--ink-2);
}

.mh-issue-trace {
  margin: 0;
  max-height: 280px;
  overflow: auto;
  font-size: 15px;
}

.mh-issue-shot {
  max-height: 360px;
  border-radius: 4px;
  border: 1px solid var(--rule);
}
</style>
