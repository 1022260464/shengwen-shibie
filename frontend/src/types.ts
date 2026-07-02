export interface HealthResponse {
  status: string
  mode?: string
  asr_backend?: string
  voiceprint_backend: string
  tts_backend?: string
  voiceprint_threshold?: number
  embedding_dim?: number
  storage_backend?: string
}

export interface ChallengeResponse {
  challenge_id: string
  digits: number[]
  prompt_vi: string
  expires_at: string
}

export interface TtsResponse {
  text: string
  label: string
  filename: string
  audio_url: string
  audio_path: string
  tts_backend: string
  voice: string
}

export interface EnrollResponse {
  enrollment_id?: string
  user_id: string
  appid?: string
  enrolled: boolean
  duplicate_lookup_ms?: number | null
  duplicate_threshold?: number
  duplicate_candidates?: DuplicateCandidate[]
  duplicate_top_candidates?: DuplicateCandidate[]
  voiceprint_backend: string
  audio_filename: string
  model_audio_filename: string
  reasons?: string[]
}

export interface DuplicateCandidate {
  template_id: string | null
  enrollment_id?: string | null
  user_id: string
  voiceprint_score: number
}

export interface TopkCheckResponse {
  check_id: string
  user_id: string
  appid?: string
  passed: boolean
  duplicate_lookup_ms: number | null
  duplicate_threshold: number
  duplicate_candidates: DuplicateCandidate[]
  duplicate_top_candidates: DuplicateCandidate[]
  voiceprint_backend: string
  audio_filename: string
  model_audio_filename: string
  reasons: string[]
}

export interface VerifyResponse {
  verification_id: string
  user_id?: string
  appid?: string
  passed: boolean
  expected_digits?: number[]
  spoken_digits?: number[]
  asr_text?: string
  content_match?: boolean
  voiceprint_match: boolean
  voiceprint_score: number | null
  voiceprint_threshold: number
  asr_backend?: string
  voiceprint_backend: string
  audio_filename: string
  model_audio_filename: string
  reasons: string[]
}

export type ApiResult =
  | HealthResponse
  | ChallengeResponse
  | TtsResponse
  | EnrollResponse
  | TopkCheckResponse
  | VerifyResponse
  | string
  | null
