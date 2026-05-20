<script setup lang="ts">
import type { HealthResponse } from '../../types'

defineProps<{
  health: HealthResponse | null
}>()
</script>

<template>
  <aside class="status">
    <template v-if="health">
      <div class="status__line">状态：{{ health.status }}</div>
      <div class="status__line">模式：{{ health.mode ?? 'voiceprint_only' }}</div>
      <div class="status__line">声纹：{{ health.voiceprint_backend }}</div>
      <div class="status__line">维度：{{ health.embedding_dim ?? '-' }}</div>
      <div class="status__line">存储：{{ health.storage_backend ?? '-' }}</div>
      <div class="status__line">阈值：{{ health.voiceprint_threshold ?? '-' }}</div>
    </template>
    <template v-else>
      <div class="status__line">等待服务检查...</div>
    </template>
  </aside>
</template>

<style scoped>
.status {
  min-width: 250px;
  border: 1px solid var(--line);
  background: var(--surface);
  padding: 10px 12px;
  border-radius: 8px;
  color: var(--muted);
  font-size: 13px;
}

.status__line + .status__line {
  margin-top: 3px;
}
</style>
