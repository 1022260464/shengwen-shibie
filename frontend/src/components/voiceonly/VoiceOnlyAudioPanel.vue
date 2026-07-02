<script setup lang="ts">
import { computed, shallowRef } from 'vue'

const userId = defineModel<string>('userId', { required: true })
const appid = defineModel<string>('appid', { required: true })
const consent = defineModel<boolean>('consent', { required: true })

const props = defineProps<{
  selectedAudio: File | null
  recordedAudio: File | null
  busyAction: string | null
  statusMessage: string
  statusKind: 'idle' | 'ok' | 'fail'
}>()

const emit = defineEmits<{
  checkHealth: []
  selectAudio: [file: File]
  clearSelectedAudio: []
  recordedAudio: [file: File]
  enroll: []
  topkCheck: []
  verify: []
}>()

const previewUrl = shallowRef<string | null>(null)
const recorder = shallowRef<MediaRecorder | null>(null)
const chunks = shallowRef<Blob[]>([])

const activeFileName = computed(() => props.selectedAudio?.name ?? props.recordedAudio?.name ?? '尚未选择音频')
const canUseAudio = computed(() => Boolean((props.selectedAudio ?? props.recordedAudio) && consent.value && appid.value.trim()))
const statusClass = computed(() => ({
  'status-box': true,
  'status-box--ok': props.statusKind === 'ok',
  'status-box--fail': props.statusKind === 'fail',
}))

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = URL.createObjectURL(file)
  emit('selectAudio', file)
}

async function startRecording() {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
  chunks.value = []
  recorder.value = new MediaRecorder(stream)
  recorder.value.ondataavailable = (event) => {
    if (event.data.size > 0) chunks.value = [...chunks.value, event.data]
  }
  recorder.value.onstop = () => {
    const blob = new Blob(chunks.value, { type: recorder.value?.mimeType || 'audio/webm' })
    const file = new File([blob], 'voice-only-recording.webm', { type: blob.type })
    if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
    previewUrl.value = URL.createObjectURL(blob)
    emit('recordedAudio', file)
    stream.getTracks().forEach((track) => track.stop())
  }
  recorder.value.start()
}

function stopRecording() {
  if (recorder.value && recorder.value.state !== 'inactive') {
    recorder.value.stop()
  }
}
</script>

<template>
  <section class="panel">
    <h2 class="panel__title">纯声纹测试</h2>

    <label class="field">
      <span class="field__label">用户 ID</span>
      <input v-model="userId" class="field__input" type="text" autocomplete="off" />
    </label>

    <label class="field">
      <span class="field__label">AppID</span>
      <input v-model="appid" class="field__input" type="text" autocomplete="off" />
    </label>

    <label class="field">
      <span class="field__label">上传音频文件</span>
      <input class="field__file" type="file" accept=".wav,.mp3,.m4a,.webm,audio/*" @change="onFileChange" />
    </label>

    <div class="record-actions">
      <button class="button button--secondary" type="button" :disabled="recorder?.state === 'recording'" @click="startRecording">
        开始录音
      </button>
      <button class="button button--danger" type="button" :disabled="recorder?.state !== 'recording'" @click="stopRecording">
        停止
      </button>
    </div>

    <audio v-if="previewUrl" class="audio" controls :src="previewUrl"></audio>

    <p class="hint">当前音频：{{ activeFileName }}</p>
    <p :class="statusClass">{{ statusMessage }}</p>

    <label class="consent">
      <input v-model="consent" type="checkbox" />
      <span>用户已明确同意采集录音和声纹用于身份验证。</span>
    </label>

    <div class="panel__actions">
      <button class="button button--secondary" type="button" :disabled="busyAction === 'health'" @click="emit('checkHealth')">
        {{ busyAction === 'health' ? '检查中...' : '检查服务' }}
      </button>
      <button class="button" type="button" :disabled="busyAction === 'enroll' || !canUseAudio" @click="emit('enroll')">
        {{ busyAction === 'enroll' ? '注册中...' : '注册声纹' }}
      </button>
      <button class="button button--secondary" type="button" :disabled="busyAction === 'topk' || !canUseAudio" @click="emit('topkCheck')">
        {{ busyAction === 'topk' ? '检验中...' : 'TopK 检验' }}
      </button>
      <button class="button" type="button" :disabled="busyAction === 'verify' || !canUseAudio" @click="emit('verify')">
        {{ busyAction === 'verify' ? '验证中...' : '验证声纹' }}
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

.panel__title {
  margin: 0 0 14px;
  font-size: 17px;
}

.field {
  display: grid;
  gap: 7px;
}

.field + .field {
  margin-top: 12px;
}

.field__label,
.hint {
  color: var(--muted);
  font-size: 13px;
}

.field__input,
.field__file {
  min-height: 40px;
  border: 1px solid var(--line);
  border-radius: 7px;
  padding: 9px;
  font: inherit;
}

.record-actions,
.panel__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
  margin-top: 12px;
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

.button--danger {
  border-color: var(--danger);
  background: var(--danger);
}

.button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.audio {
  width: 100%;
  margin-top: 12px;
}

.status-box {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 10px 12px;
  color: var(--muted);
  font-size: 13px;
}

.status-box--ok {
  border-color: #abefc6;
  color: var(--ok);
  background: #f6fef9;
}

.status-box--fail {
  border-color: #fecdca;
  color: var(--danger);
  background: #fffbfa;
}

.consent {
  display: flex;
  gap: 10px;
  align-items: start;
  margin-top: 12px;
  color: var(--ink);
  font-size: 14px;
  font-weight: 560;
}

.consent input {
  width: 18px;
  height: 18px;
  margin-top: 2px;
}
</style>
