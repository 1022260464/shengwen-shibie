import type {
  ChallengeResponse,
  EnrollResponse,
  HealthResponse,
  TopkCheckResponse,
  TtsResponse,
  VerifyResponse,
} from '../types'

async function readJson<T>(response: Response): Promise<T> {
  const text = await response.text()
  const body = text ? JSON.parse(text) : null

  if (!response.ok) {
    throw new Error(JSON.stringify({ status: response.status, body }, null, 2))
  }

  return body as T
}

export function useVoiceprintApi() {
  function url(path: string) {
    return path
  }

  async function health() {
    const response = await fetch(url('/health'))
    return readJson<HealthResponse>(response)
  }

  async function createChallenge(length: number) {
    const response = await fetch(url('/api/challenges'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ length }),
    })
    return readJson<ChallengeResponse>(response)
  }

  async function synthesizeChallenge(challengeId: string, label: string) {
    const response = await fetch(url('/api/tts'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ challenge_id: challengeId, label }),
    })
    return readJson<TtsResponse>(response)
  }

  async function enroll(userId: string, audio: File): Promise<EnrollResponse>
  async function enroll(userId: string, appid: string, audio: File): Promise<EnrollResponse>
  async function enroll(userId: string, appidOrAudio: string | File, audio?: File) {
    const appid = typeof appidOrAudio === 'string' ? appidOrAudio : ''
    const audioFile = appidOrAudio instanceof File ? appidOrAudio : audio
    const form = new FormData()
    form.append('user_id', userId)
    if (appid) form.append('appid', appid)
    if (audioFile) form.append('audio', audioFile)

    const response = await fetch(url('/api/enroll'), {
      method: 'POST',
      body: form,
    })
    return readJson<EnrollResponse>(response)
  }

  async function verify(userId: string, challengeId: string, audio: File) {
    const form = new FormData()
    form.append('user_id', userId)
    form.append('challenge_id', challengeId)
    form.append('audio', audio)

    const response = await fetch(url('/api/verify'), {
      method: 'POST',
      body: form,
    })
    return readJson<VerifyResponse>(response)
  }

  async function verifyVoiceOnly(userId: string, appid: string, audio: File) {
    const form = new FormData()
    form.append('user_id', userId)
    form.append('appid', appid)
    form.append('audio', audio)

    const response = await fetch(url('/api/verify'), {
      method: 'POST',
      body: form,
    })
    return readJson<VerifyResponse>(response)
  }

  async function topkCheckVoiceOnly(userId: string, appid: string, audio: File) {
    const form = new FormData()
    form.append('user_id', userId)
    form.append('appid', appid)
    form.append('audio', audio)

    const response = await fetch(url('/api/topk-check'), {
      method: 'POST',
      body: form,
    })
    return readJson<TopkCheckResponse>(response)
  }

  return {
    health,
    createChallenge,
    synthesizeChallenge,
    enroll,
    verify,
    verifyVoiceOnly,
    topkCheckVoiceOnly,
  }
}
