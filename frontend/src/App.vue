<script setup lang="ts">
import { shallowRef } from 'vue'
import VoiceprintConsole from './components/VoiceprintConsole.vue'
import VoiceOnlyConsole from './components/VoiceOnlyConsole.vue'

const mode = shallowRef<'voiceOnly' | 'full'>('voiceOnly')
</script>

<template>
  <div class="app-shell">
    <nav class="mode-switch" aria-label="测试模式">
      <button
        :class="['mode-switch__button', { 'mode-switch__button--active': mode === 'voiceOnly' }]"
        type="button"
        @click="mode = 'voiceOnly'"
      >
        纯声纹
      </button>
      <button
        :class="['mode-switch__button', { 'mode-switch__button--active': mode === 'full' }]"
        type="button"
        @click="mode = 'full'"
      >
        完整挑战
      </button>
    </nav>

    <VoiceOnlyConsole v-if="mode === 'voiceOnly'" />
    <VoiceprintConsole v-else />
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.mode-switch {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  gap: 8px;
  justify-content: center;
  border-bottom: 1px solid var(--line);
  background: rgba(244, 247, 251, 0.94);
  padding: 10px 16px;
  backdrop-filter: blur(8px);
}

.mode-switch__button {
  min-height: 36px;
  border: 1px solid var(--line);
  border-radius: 7px;
  padding: 0 14px;
  color: var(--muted);
  background: var(--surface);
  font: inherit;
  font-weight: 720;
  cursor: pointer;
}

.mode-switch__button--active {
  border-color: var(--accent);
  color: #fff;
  background: var(--accent);
}
</style>
