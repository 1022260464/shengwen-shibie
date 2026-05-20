<script setup lang="ts">
import { computed, onMounted, shallowRef } from 'vue'
import { useVoiceprintApi } from '../composables/useVoiceprintApi'
import type {
  ApiResult,
  ChallengeResponse,
  HealthResponse,
  TtsResponse,
  VerifyResponse,
} from '../types'
import AudioPanel from './voiceprint/AudioPanel.vue'
import ChallengePanel from './voiceprint/ChallengePanel.vue'
import ResponsePanel from './voiceprint/ResponsePanel.vue'
import StatusBar from './voiceprint/StatusBar.vue'

const api = useVoiceprintApi()

const userId = shallowRef('api-test-user')
const challengeLength = shallowRef(4)
const challenge = shallowRef<ChallengeResponse | null>(null)
const health = shallowRef<HealthResponse | null>(null)
const tts = shallowRef<TtsResponse | null>(null)
const generatedAudio = shallowRef<File | null>(null)
const selectedAudio = shallowRef<File | null>(null)
const result = shallowRef<ApiResult>('等待操作...')
const busyAction = shallowRef<string | null>(null)
const consent = shallowRef(false)
const statusMessage = shallowRef('页面已加载，等待检查服务。')
const statusKind = shallowRef<'idle' | 'ok' | 'fail'>('idle')

const activeAudio = computed(() => selectedAudio.value ?? generatedAudio.value)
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
    '正在检查服务...',
    () => api.health(),
    () => '服务连接正常。',
  )
  if (response) health.value = response
}

async function createChallenge() {
  const response = await runAction(
    'challenge',
    '正在生成随机数字...',
    () => api.createChallenge(challengeLength.value),
    (value) => `随机数字已生成：${value.prompt_vi}`,
  )
  if (response) {
    challenge.value = response
    tts.value = null
    generatedAudio.value = null
  }
}

async function synthesizeChallenge() {
  if (!challenge.value) {
    statusMessage.value = '请先生成随机数字 challenge。'
    statusKind.value = 'fail'
    return
  }

  const label = `${userId.value}-${challenge.value.challenge_id.slice(0, 8)}`
  const response = await runAction(
    'tts',
    '正在生成 AI 测试语音...',
    () => api.synthesizeChallenge(challenge.value!.challenge_id, label),
    (value) => `AI 测试语音已生成：${value.filename}`,
  )

  if (!response) return

  tts.value = response
  const audioResponse = await fetch(response.audio_url)
  const blob = await audioResponse.blob()
  generatedAudio.value = new File([blob], response.filename, {
    type: blob.type || 'audio/mpeg',
  })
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
    () => api.enroll(userId.value, activeAudio.value!),
    (value) => `声纹注册成功：${value.audio_filename}`,
  )
}

async function verifyChallenge() {
  if (!challenge.value) {
    statusMessage.value = '请先生成随机数字 challenge。'
    statusKind.value = 'fail'
    return
  }

  if (!canSubmitAudio.value || !activeAudio.value) {
    statusMessage.value = '请先准备音频并勾选用户同意。'
    statusKind.value = 'fail'
    return
  }

  await runAction(
    'verify',
    '正在上传音频并验证随机数字和声纹...',
    () => api.verify(userId.value, challenge.value!.challenge_id, activeAudio.value!),
    (value: VerifyResponse) =>
      value.passed ? '验证通过。' : `验证未通过：${value.reasons.join(', ')}`,
  )
}
</script>

<template>
  <main class="console">
    <header class="console__header">
      <div>
        <h1 class="console__title">越南声纹验证测试台</h1>
        <p class="console__subtitle">随机数字挑战、越南语 ASR、声纹注册与验证</p>
      </div>
      <StatusBar :health="health" />
    </header>

    <div class="console__grid">
      <section class="console__stack">
        <ChallengePanel
          v-model:length="challengeLength"
          v-model:user-id="userId"
          :challenge="challenge"
          :busy-action="busyAction"
          @check-health="checkHealth"
          @create-challenge="createChallenge"
          @synthesize="synthesizeChallenge"
        />

        <AudioPanel
          v-model:consent="consent"
          :tts="tts"
          :generated-audio="generatedAudio"
          :selected-audio="selectedAudio"
          :busy-action="busyAction"
          :status-message="statusMessage"
          :status-kind="statusKind"
          @select-audio="selectedAudio = $event"
          @clear-selected-audio="selectedAudio = null"
          @recorded-audio="generatedAudio = $event"
          @enroll="enrollVoiceprint"
          @verify="verifyChallenge"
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
  letter-spacing: 0;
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
