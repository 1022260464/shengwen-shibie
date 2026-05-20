<script setup lang="ts">
import { computed } from 'vue'
import type { ApiResult } from '../../types'

const props = defineProps<{
  result: ApiResult
}>()

const responseText = computed(() => {
  if (typeof props.result === 'string') return props.result
  return JSON.stringify(props.result, null, 2)
})

const badge = computed(() => {
  if (typeof props.result !== 'object' || props.result === null) return 'READY'
  if ('passed' in props.result) return props.result.passed ? 'PASS' : 'FAIL'
  if ('enrolled' in props.result) return props.result.enrolled ? 'PASS' : 'FAIL'
  return 'READY'
})
</script>

<template>
  <section class="response">
    <div class="response__head">
      <h2 class="response__title">响应</h2>
      <span :class="['badge', `badge--${badge.toLowerCase()}`]">{{ badge }}</span>
    </div>
    <pre class="response__body">{{ responseText }}</pre>
  </section>
</template>

<style scoped>
.response {
  min-height: 560px;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
}

.response__head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 14px 16px;
  border-bottom: 1px solid var(--line);
}

.response__title {
  margin: 0;
  font-size: 17px;
}

.badge {
  border-radius: 999px;
  padding: 5px 10px;
  background: #eef4ff;
  color: #3538cd;
  font-size: 12px;
  font-weight: 740;
}

.badge--pass {
  background: #ecfdf3;
  color: var(--ok);
}

.badge--fail {
  background: #fef3f2;
  color: var(--danger);
}

.response__body {
  margin: 0;
  min-height: 505px;
  padding: 16px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
  background: #101828;
  color: #e6edf7;
  font-size: 13px;
  line-height: 1.5;
}
</style>
