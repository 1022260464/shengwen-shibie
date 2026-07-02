<script setup lang="ts">
import { computed, onMounted, shallowRef } from 'vue'
import { useVoiceprintApi } from '../composables/useVoiceprintApi'
import type { ApiResult, HealthResponse, TopkCheckResponse, VerifyResponse } from '../types'
import ResponsePanel from './voiceprint/ResponsePanel.vue'
import VoiceOnlyAudioPanel from './voiceonly/VoiceOnlyAudioPanel.vue'
import VoiceOnlyStatusBar from './voiceonly/VoiceOnlyStatusBar.vue'

const api = useVoiceprintApi()

const userId = shallowRef('user001')
const appid = shallowRef('voice-demo')
const health = shallowRef<HealthResponse | null>(null)
const selectedAudio = shallowRef<File | null>(null)
const recordedAudio = shallowRef<File | null>(null)
const result = shallowRef<ApiResult>('等待操作...')
const busyAction = shallowRef<string | null>(null)
const consent = shallowRef(false)
const statusMessage = shallowRef('页面已加载，等待检查服务。')
const statusKind = shallowRef<'idle' | 'ok' | 'fail'>('idle')

const activeAudio = computed(() => selectedAudio.value ?? recordedAudio.value)
const canSubmitAudio = computed(() => Boolean(activeAudio.value && consent.value))

onMounted(() => {
  void checkHealth()
})

async function runAction<T>(
  key: string,
  pendingMessage: string,
  action: () => Promise<T>,
  successMessage: (value: T) => string,
) {
  busyAction.value = key
  statusMessage.value = pendingMessage
  statusKind.value = 'idle'

  try {
    const value = await action()
    result.value = value as ApiResult
    statusMessage.value = successMessage(value)
    statusKind.value = 'ok'
    return value
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    result.value = message
    statusMessage.value = message
    statusKind.value = 'fail'
    return null
  } finally {
    busyAction.value = null
  }
}

async function checkHealth() {
  const response = await runAction(
    'health',
    '正在检查纯声纹服务...',
    () => api.health(),
    () => '纯声纹服务连接正常。',
  )
  if (response) health.value = response
}

async function enrollVoiceprint() {
  if (!canSubmitAudio.value || !activeAudio.value) {
    statusMessage.value = '请先准备音频并勾选用户同意。'
    statusKind.value = 'fail'
    return
  }

  await runAction(
    'enroll',
    '正在上传音频并注册声纹...',
    () => api.enroll(userId.value, appid.value, activeAudio.value!),
    (value) => (value.enrolled ? `声纹注册成功：${value.audio_filename}` : `注册未通过：${value.reasons?.join(', ')}`),
  )
}

async function topkCheckVoiceprint() {
  if (!canSubmitAudio.value || !activeAudio.value) {
    statusMessage.value = '请先准备音频并勾选用户同意。'
    statusKind.value = 'fail'
    return
  }

  await runAction(
    'topk',
    '正在上传音频并进行 TopK 模板检验...',
    () => api.topkCheckVoiceOnly(userId.value, appid.value, activeAudio.value!),
    (value: TopkCheckResponse) =>
      value.passed ? 'TopK 检验通过，未命中疑似重复模板。' : `TopK 检验未通过：${value.reasons.join(', ')}`,
  )
}

async function verifyVoiceprint() {
  if (!canSubmitAudio.value || !activeAudio.value) {
    statusMessage.value = '请先准备音频并勾选用户同意。'
    statusKind.value = 'fail'
    return
  }

  await runAction(
    'verify',
    '正在上传音频并验证声纹...',
    () => api.verifyVoiceOnly(userId.value, appid.value, activeAudio.value!),
    (value: VerifyResponse) =>
      value.passed ? '声纹验证通过。' : `声纹验证未通过：${value.reasons.join(', ')}`,
  )
}
</script>

<template>
  <main class="console">
    <header class="console__header">
      <div>
        <h1 class="console__title">纯声纹验证测试台</h1>
        <p class="console__subtitle">CAM++ ONNX、192 维 embedding、PostgreSQL pgvector</p>
      </div>
      <VoiceOnlyStatusBar :health="health" />
    </header>

    <div class="console__grid">
      <section class="console__stack">
        <VoiceOnlyAudioPanel
          v-model:consent="consent"
          v-model:user-id="userId"
          v-model:appid="appid"
          :selected-audio="selectedAudio"
          :recorded-audio="recordedAudio"
          :busy-action="busyAction"
          :status-message="statusMessage"
          :status-kind="statusKind"
          @check-health="checkHealth"
          @select-audio="selectedAudio = $event"
          @clear-selected-audio="selectedAudio = null"
          @recorded-audio="recordedAudio = $event"
          @enroll="enrollVoiceprint"
          @topk-check="topkCheckVoiceprint"
          @verify="verifyVoiceprint"
        />
      </section>

      <ResponsePanel :result="result" />
    </div>
  </main>
</template>

<style scoped>
.console {
  width: min(1180px, calc(100% - 32px));
  margin: 0 auto;
  padding: 28px 0 36px;
}

.console__header {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 20px;
  padding: 10px 0 22px;
}

.console__title {
  margin: 0;
  font-size: clamp(28px, 4vw, 42px);
  font-weight: 760;
}

.console__subtitle {
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 14px;
}

.console__grid {
  display: grid;
  grid-template-columns: minmax(330px, 440px) 1fr;
  gap: 18px;
  align-items: start;
}

.console__stack {
  display: grid;
  gap: 16px;
}

@media (max-width: 860px) {
  .console__header,
  .console__grid {
    display: block;
  }

  .console__grid {
    margin-top: 16px;
  }

  .console__stack {
    margin-bottom: 16px;
  }
}
</style>
