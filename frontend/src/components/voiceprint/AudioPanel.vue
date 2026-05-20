<script setup lang="ts">
import { computed, shallowRef } from 'vue'
import type { TtsResponse } from '../../types'

const consent = defineModel<boolean>('consent', { required: true })

const props = defineProps<{
  tts: TtsResponse | null
  generatedAudio: File | null
  selectedAudio: File | null
  busyAction: string | null
  statusMessage: string
  statusKind: 'idle' | 'ok' | 'fail'
}>()

const emit = defineEmits<{
  selectAudio: [file: File]
  clearSelectedAudio: []
  recordedAudio: [file: File]
  enroll: []
  verify: []
}>()

const previewUrl = shallowRef<string | null>(null)
const recorder = shallowRef<MediaRecorder | null>(null)
const chunks = shallowRef<Blob[]>([])

const activeFileName = computed(() => props.selectedAudio?.name ?? props.generatedAudio?.name ?? '尚未选择音频')
const statusClass = computed(() => ({
  'status-box': true,
  'status-box--ok': props.statusKind === 'ok',
  'status-box--fail': props.statusKind === 'fail',
}))

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return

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
    const file = new File([blob], 'browser-recording.webm', { type: blob.type })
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
    <h2 class="panel__title">语音</h2>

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

    <div class="audio-meta" v-if="tts">
      <div class="meta-row"><b>来源</b><span>AI 测试语音</span></div>
      <div class="meta-row"><b>标签</b><span>{{ tts.label }}</span></div>
      <div class="meta-row"><b>文件名</b><span>{{ tts.filename }}</span></div>
      <div class="meta-row"><b>文本</b><span>{{ tts.text }}</span></div>
      <div class="meta-row"><b>URL</b><a :href="tts.audio_url" target="_blank" rel="noreferrer">{{ tts.audio_url }}</a></div>
    </div>

    <audio v-if="previewUrl || tts" class="audio" controls :src="previewUrl ?? tts?.audio_url"></audio>

    <p class="hint">当前音频：{{ activeFileName }}</p>
    <p :class="statusClass">{{ statusMessage }}</p>

    <label class="consent">
      <input v-model="consent" type="checkbox" />
      <span>用户已明确同意采集录音和声纹用于防欺诈验证。</span>
    </label>

    <div class="panel__actions">
      <button class="button" :disabled="busyAction === 'enroll'" @click="emit('enroll')">
        {{ busyAction === 'enroll' ? '注册中...' : '注册声纹' }}
      </button>
      <button class="button" :disabled="busyAction === 'verify'" @click="emit('verify')">
        {{ busyAction === 'verify' ? '验证中...' : '验证挑战' }}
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

.field__label,
.hint {
  color: var(--muted);
  font-size: 13px;
}

.field__file {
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

.audio-meta {
  display: grid;
  gap: 8px;
  margin-top: 12px;
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px;
  background: #f8fafc;
}

.meta-row {
  display: grid;
  grid-template-columns: 86px 1fr;
  gap: 10px;
  font-size: 13px;
  line-height: 1.4;
}

.meta-row b {
  color: var(--muted);
}

.meta-row a {
  color: var(--accent-strong);
  overflow-wrap: anywhere;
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
