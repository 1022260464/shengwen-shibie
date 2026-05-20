import type {
  ChallengeResponse,
  EnrollResponse,
  HealthResponse,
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

  async function enroll(userId: string, audio: File) {
    const form = new FormData()
    form.append('user_id', userId)
    form.append('audio', audio)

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

  async function verifyVoiceOnly(userId: string, audio: File) {
    const form = new FormData()
    form.append('user_id', userId)
    form.append('audio', audio)

    const response = await fetch(url('/api/verify'), {
      method: 'POST',
      body: form,
    })
    return readJson<VerifyResponse>(response)
  }

  return {
    health,
    createChallenge,
    synthesizeChallenge,
    enroll,
    verify,
    verifyVoiceOnly,
  }
}
