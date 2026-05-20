<script setup lang="ts">
import type { ChallengeResponse } from '../../types'

const userId = defineModel<string>('userId', { required: true })
const length = defineModel<number>('length', { required: true })

defineProps<{
  challenge: ChallengeResponse | null
  busyAction: string | null
}>()

const emit = defineEmits<{
  checkHealth: []
  createChallenge: []
  synthesize: []
}>()
</script>

<template>
  <section class="panel">
    <div class="panel__header">
      <h2 class="panel__title">挑战</h2>
      <button class="button button--secondary" :disabled="busyAction === 'health'" @click="emit('checkHealth')">
        {{ busyAction === 'health' ? '检查中...' : '检查服务' }}
      </button>
    </div>

    <div class="panel__row">
      <label class="field">
        <span class="field__label">用户 ID</span>
        <input v-model="userId" class="field__input" />
      </label>

      <label class="field">
        <span class="field__label">数字长度</span>
        <select v-model.number="length" class="field__input">
          <option :value="4">4</option>
          <option :value="5">5</option>
          <option :value="6">6</option>
        </select>
      </label>
    </div>

    <div class="challenge">
      <div class="challenge__id">{{ challenge?.challenge_id ?? '尚未生成 challenge' }}</div>
      <div class="challenge__prompt">{{ challenge?.prompt_vi ?? '-' }}</div>
      <div class="challenge__meta">
        {{ challenge ? `expires_at: ${challenge.expires_at}` : '先生成随机数字，再朗读上传。' }}
      </div>
    </div>

    <div class="panel__actions">
      <button class="button" :disabled="busyAction === 'challenge'" @click="emit('createChallenge')">
        {{ busyAction === 'challenge' ? '生成中...' : '生成随机数字' }}
      </button>
      <button class="button button--secondary" :disabled="!challenge || busyAction === 'tts'" @click="emit('synthesize')">
        {{ busyAction === 'tts' ? '生成中...' : '生成 AI 测试语音' }}
      </button>
    </div>
  </section>
</template>

<style scoped>
.panel {
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--surface);
  padding: 18px;
}

.panel__header,
.panel__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
}

.panel__actions {
  justify-content: flex-start;
  margin-top: 14px;
}

.panel__title {
  margin: 0;
  font-size: 17px;
}

.panel__row {
  display: grid;
  grid-template-columns: 1fr 128px;
  gap: 10px;
  margin-top: 14px;
}

.field {
  display: grid;
  gap: 7px;
}

.field__label,
.challenge__id,
.challenge__meta {
  color: var(--muted);
  font-size: 13px;
}

.field__input {
  height: 40px;
  border: 1px solid var(--line);
  border-radius: 7px;
  padding: 0 11px;
  color: var(--ink);
  background: #fff;
  font: inherit;
}

.challenge {
  display: grid;
  gap: 7px;
  min-height: 92px;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 14px;
  margin-top: 14px;
  background: #f8fafc;
}

.challenge__prompt {
  color: var(--accent-strong);
  font-size: clamp(24px, 5vw, 40px);
  font-weight: 780;
  line-height: 1.05;
  word-break: break-word;
}

.button {
  min-height: 40px;
  border: 1px solid var(--accent);
  border-radius: 7px;
  padding: 0 14px;
  color: #fff;
  background: var(--accent);
  font: inherit;
  font-weight: 720;
  cursor: pointer;
}

.button--secondary {
  color: var(--accent);
  background: #fff;
}

.button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
</style>
