import type {
  AssistantReply,
  BenchmarkResult,
  CalendarFeedItem,
  ChronotypeResponse,
  Commitment,
  ContactItem,
  CoworkRunResult,
  CustomToolItem,
  DebriefResponse,
  DiagnoseResponse,
  EmailScanResult,
  EmailStatus,
  ExcusesMirrorResponse,
  GapSuggestionResponse,
  IfThenRuleItem,
  IngestResponse,
  LanguageInfo,
  LedgerResponse,
  MorningTriageResponse,
  NoteItem,
  PactCardData,
  ProcrastinationWarning,
  RaceResult,
  ResearchPack,
  SubtaskItem,
  TelemetrySummary,
  TrustMemoryResponse,
} from './types'

export const API_BASE = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '')

const SESSION_KEY = 'pakka_session_id'

function generateSessionId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `pk_${crypto.randomUUID().replace(/-/g, '')}`
  }
  return `pk_${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`
}

export function getSessionId(): string {
  if (typeof window === 'undefined') return 'default'
  try {
    let sid = window.localStorage.getItem(SESSION_KEY)
    if (!sid || sid.length < 8) {
      sid = generateSessionId()
      window.localStorage.setItem(SESSION_KEY, sid)
    }
    return sid
  } catch {
    return 'default'
  }
}

export function rotateSessionId(): string {
  const next = generateSessionId()
  if (typeof window !== 'undefined') {
    try {
      window.localStorage.setItem(SESSION_KEY, next)
    } catch {
      // ignore storage quota errors
    }
  }
  return next
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const fullUrl = url.startsWith('http') ? url : `${API_BASE}${url}`
  const headers = new Headers(init?.headers)
  headers.set('X-Pakka-Session', getSessionId())
  const res = await fetch(fullUrl, { ...init, headers })
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const data = await res.json()
      if (data?.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch {
      // ignore
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => req<{ status: string; active_products: number; total_products: number }>('/api/health'),
  usage: () =>
    req<{
      guard_enabled: boolean
      date_ist: string
      daily_used: number
      daily_limit: number
      daily_remaining: number
      per_min_used: number
      per_min_limit: number
    }>('/api/usage'),
  sessionInfo: () =>
    req<{ session_id: string; commitments: number; utterances: number; notes: number; active_ws_sessions: number }>(
      '/api/session/info',
    ),
  resetSession: () => req<{ session_id: string; deleted: Record<string, number> }>('/api/session/reset', { method: 'POST' }),
  devClock: () =>
    req<{ session_id: string; simulated: boolean; offset_seconds: number; effective_ist: string; real_ist: string }>(
      '/api/dev/clock',
    ),
  setDevClock: (payload: { target_iso?: string; offset_minutes?: number }) =>
    req<{
      session_id: string
      simulated: boolean
      offset_seconds: number
      effective_ist: string
      real_ist: string
      reminders_fired: Array<{ commitment: Commitment; minutes_until_due: number }>
    }>('/api/dev/clock', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  resetDevClock: () =>
    req<{ session_id: string; simulated: boolean; offset_seconds: number; effective_ist: string; real_ist: string }>(
      '/api/dev/clock/reset',
      { method: 'POST' },
    ),
  languages: () => req<{ languages: LanguageInfo[]; default: string }>('/api/languages'),
  notes: () => req<{ notes: NoteItem[] }>('/api/notes'),
  deleteNote: (id: string) => req<{ deleted: boolean; id: string }>(`/api/notes/${id}`, { method: 'DELETE' }),
  listContacts: () => req<{ contacts: ContactItem[] }>('/api/contacts'),
  saveContact: (payload: { name: string; phone?: string; email?: string; relation?: string; aliases?: string }) =>
    req<ContactItem>('/api/contacts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteContact: (id: string) => req<{ deleted: boolean; id: string }>(`/api/contacts/${id}`, { method: 'DELETE' }),
  ledger: () => req<LedgerResponse>('/api/ledger'),
  telemetry: () => req<TelemetrySummary>('/api/telemetry'),

  ingestText: (text: string, language_code: string, source_type = 'manual_text') =>
    req<IngestResponse>('/api/ingest-text', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, language_code, source_type, stt_engine: 'text' }),
    }),

  ingestAudio: (blob: Blob, mode: 'auto' | 'dictate' | 'saaras', language_code: string) => {
    const fd = new FormData()
    fd.append('file', blob, 'ambient_segment.wav')
    fd.append('mode', mode)
    fd.append('language_code', language_code)
    return req<IngestResponse>('/api/ingest-audio', { method: 'POST', body: fd })
  },

  ingestDocument: (file: File, language_code: string) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('language_code', language_code)
    return req<IngestResponse>('/api/ingest-document', { method: 'POST', body: fd })
  },

  confirmCommitment: (id: string) => req<Commitment>(`/api/commitments/${id}/confirm`, { method: 'POST' }),

  completeCommitment: (id: string) => req<Commitment>(`/api/commitments/${id}/complete`, { method: 'POST' }),

  deferCommitment: (id: string, reason = 'Will do it later') =>
    req<{
      commitment: Commitment
      circuit_breaker_triggered: boolean
      protected_blocked?: boolean
      message?: string
      deferral_risk_prob: number
    }>(
      `/api/commitments/${id}/defer`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ reason }),
      },
    ),

  translateDraft: (id: string, target_language_code: string) =>
    req<{
      commitment: Commitment
      translated_text: string
      target_language_code: string
      integrity_ok?: boolean
      warnings?: string[]
    }>(
      `/api/commitments/${id}/translate`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target_language_code }),
      },
    ),

  rescueUtterance: (id: string) =>
    req<{ rescued: boolean; commitment: Commitment }>(`/api/utterances/${id}/rescue`, {
      method: 'POST',
    }),

  startCircuitBreaker: (id: string, language_code = 'hi-IN') =>
    req<{
      commitment: Commitment
      session_id: string
      agent_mode: string
      opening_line: string
      audio_base64: string | null
      audio_format: string
      tts_engine: string
      voice_agent_meta: Record<string, unknown>
    }>(`/api/circuit-breaker/${id}/start?language_code=${encodeURIComponent(language_code)}`, {
      method: 'POST',
    }),

  respondCircuitBreaker: (id: string, user_message: string, language_code: string, mark_unlocked = false) =>
    req<{
      reply_text: string
      audio_base64: string | null
      audio_format: string
      commitment: Commitment
      unlocked: boolean
    }>(`/api/circuit-breaker/${id}/respond`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_message, language_code, mark_unlocked }),
    }),

  askAssistant: (question: string, language_code = 'hi-IN', speak = true) =>
    req<AssistantReply>('/api/assistant/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, language_code, speak }),
    }),

  resolveConflict: (id: string, target_language_code = 'hi-IN') =>
    req<{
      old_due_iso: string | null
      new_due_iso: string
      new_time_label: string
      reschedule_note: string
      localized_note: string | null
      commitment: Commitment
    }>(`/api/commitments/${id}/resolve-conflict`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target_language_code }),
    }),

  researchCommitment: (id: string) =>
    req<ResearchPack>(`/api/commitments/${id}/research`, { method: 'POST' }),

  emailStatus: () => req<EmailStatus>('/api/email/status'),

  scanEmails: (use_sample = false, language_code = 'en-IN') =>
    req<EmailScanResult>('/api/email/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ use_sample, language_code }),
    }),

  voiceCloneStatus: () => req<{ configured: boolean; voice_id: string | null }>('/api/voice-clone/status'),

  registerVoiceClone: (file: Blob, name = 'Pakka Future-You', language_code = 'hi-IN') => {
    const fd = new FormData()
    fd.append('file', file, 'voice_sample.wav')
    fd.append('name', name)
    fd.append('language_code', language_code)
    return req<{ voice_id: string; name: string; status: string }>('/api/voice-clone/register', {
      method: 'POST',
      body: fd,
    })
  },

  generateDebrief: (language_code: string, use_cloned_voice = false) =>
    req<DebriefResponse>('/api/debrief/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ language_code, use_cloned_voice }),
    }),

  runInstantDemo: (reset_first = true) =>
    req<{ mode: string; api_calls_used: number; commitments: Commitment[] }>('/api/demo/instant', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ live: false, reset_first }),
    }),

  runDemoReplay: (live = true, reset_first = false) =>
    req<{ steps_completed: number; results: IngestResponse[] }>('/api/demo/replay', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ live, reset_first }),
    }),

  verifyCommitment: (commitment_id?: string, transcript?: string) =>
    req<BenchmarkResult>('/api/benchmark/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ commitment_id, transcript }),
    }),

  raceModels: (text: string) =>
    req<RaceResult>('/api/benchmark/race', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text }),
    }),

  runCoworkAgent: (prompt: string, title?: string) =>
    req<CoworkRunResult>('/api/cowork/run', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, title }),
    }),

  contentStudioVoices: (limit = 10) =>
    req<{ active_voice_id: string | null; count: number; voices: Array<{ voice_id: string; name: string; language: string }>; status: string }>(
      `/api/content-studio/voices?limit=${limit}`,
    ),

  latestBenchmark: () => req<BenchmarkResult | { status: string }>('/api/benchmark/latest'),

  trustMemory: () => req<TrustMemoryResponse>('/api/trust-memory'),
  excusesMirror: () => req<ExcusesMirrorResponse>('/api/excuses-mirror'),

  verifyProof: (id: string, file: File, language_code = 'en-IN') => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('language_code', language_code)
    return req<{
      verified: boolean
      confidence: number
      verdict: string
      summary: string
      document_chars: number
      commitment: Commitment
    }>(`/api/commitments/${id}/verify-proof`, { method: 'POST', body: fd })
  },

  generateVoiceNote: (id: string, target_language_code: string) =>
    req<{
      commitment_id: string
      target_language_code: string
      source_text: string
      translated_text: string
      integrity_ok: boolean
      warnings: string[]
      audio_base64: string | null
      audio_format: string
      filename: string
    }>(`/api/commitments/${id}/voice-note`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ target_language_code }),
    }),

  accountabilityPing: (id: string, friend_name: string, language_code = 'en-IN') =>
    req<{
      friend_name: string
      message: string
      localized_message: string | null
      whatsapp_url: string
      commitment: Commitment
    }>(`/api/commitments/${id}/accountability-ping`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ friend_name, language_code }),
    }),

  morningTriage: (cap = 3) => req<MorningTriageResponse>(`/api/triage/morning?cap=${cap}`),
  applyMorningTriage: (keep_ids: string[], overflow_mode: 'tomorrow' | 'parking_lot') =>
    req<{ kept_count: number; moved_count: number; overflow_mode: string }>('/api/triage/apply', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keep_ids, overflow_mode }),
    }),

  listTriggers: () => req<{ rules: IfThenRuleItem[] }>('/api/triggers'),
  createTrigger: (payload: { trigger_phrase: string; trigger_type: string; action_text: string; counterparty?: string }) =>
    req<IfThenRuleItem>('/api/triggers', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  deleteTrigger: (id: string) => req<{ deleted: boolean; id: string }>(`/api/triggers/${id}`, { method: 'DELETE' }),
  fireTrigger: (id: string) =>
    req<{ fired: boolean; rule_id: string; trigger_phrase: string; action_text: string; whatsapp_url: string }>(
      `/api/triggers/${id}/fire`,
      { method: 'POST' },
    ),

  gapsNow: () => req<GapSuggestionResponse>('/api/gaps/now'),

  bodyDoubleCheckin: (id: string, elapsed_seconds: number, progress_note: string, language_code: string) =>
    req<{ reply_text: string; elapsed_seconds: number; audio_base64: string | null; audio_format: string }>(
      `/api/body-double/${id}/checkin`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ elapsed_seconds, progress_note, language_code }),
      },
    ),

  listCustomTools: () => req<{ tools: CustomToolItem[] }>('/api/tools'),
  createCustomTool: (payload: {
    name: string
    description: string
    tool_kind?: 'python_sandbox' | 'url_template'
    parameters?: Record<string, unknown>
    code?: string
    url_template?: string
  }) =>
    req<CustomToolItem>('/api/tools', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  runCustomTool: (id: string, args: Record<string, unknown>) =>
    req<{ ok: boolean; tool: string; result: unknown }>(`/api/tools/${id}/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ args }),
    }),
  deleteCustomTool: (id: string) => req<{ deleted: boolean; id: string }>(`/api/tools/${id}`, { method: 'DELETE' }),

  createCommitment: (payload: {
    title: string
    direction?: 'outbound' | 'inbound'
    counterparty?: string
    due_iso?: string | null
    duration_minutes?: number
    recurrence_rule?: string | null
    status?: 'scheduled' | 'soft_maybe'
  }) =>
    req<{ commitment: Commitment; procrastination_warning: ProcrastinationWarning | null }>('/api/commitments', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateCommitment: (
    id: string,
    payload: Partial<{
      title: string
      direction: 'outbound' | 'inbound'
      counterparty: string
      due_iso: string | null
      duration_minutes: number
      recurrence_rule: string | null
      status: 'scheduled' | 'soft_maybe' | 'completed' | 'circuit_broken'
    }>,
  ) =>
    req<{
      commitment: Commitment
      procrastination_warning: ProcrastinationWarning | null
      circuit_breaker_triggered?: boolean
      protected_blocked?: boolean
      message?: string | null
    }>(`/api/commitments/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  deleteCommitment: (id: string) =>
    req<{ deleted: boolean; id: string; snapshot: Commitment }>(`/api/commitments/${id}`, { method: 'DELETE' }),

  decomposeCommitment: (id: string, language_code = 'en-IN') =>
    req<{ commitment_id: string; subtasks: SubtaskItem[]; progress_pct: number; all_done: boolean }>(
      `/api/commitments/${id}/decompose`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language_code }),
      },
    ),

  toggleSubtask: (id: string, stepId: string) =>
    req<{ commitment_id: string; subtasks: SubtaskItem[]; progress_pct: number; all_done: boolean }>(
      `/api/commitments/${id}/subtasks/${encodeURIComponent(stepId)}`,
      { method: 'PATCH' },
    ),

  diagnoseBlocker: (id: string, blocker: 'too_big' | 'low_energy' | 'perfectionism' | 'waiting_on_other', language_code = 'hi-IN') =>
    req<DiagnoseResponse>(`/api/commitments/${id}/diagnose`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ blocker, language_code }),
    }),

  createPact: (id: string) =>
    req<PactCardData>(`/api/commitments/${id}/pact`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ base_url: typeof window !== 'undefined' ? window.location.origin : '' }),
    }),

  getPublicPact: (code: string) => req<PactCardData>(`/api/pacts/${encodeURIComponent(code)}`),

  chronotype: () => req<ChronotypeResponse>('/api/insights/chronotype'),

  listCalendarFeeds: () => req<{ feeds: CalendarFeedItem[] }>('/api/calendar/feeds'),
  addCalendarFeed: (payload: { name: string; url?: string; ics_text?: string; use_sample?: boolean }) =>
    req<{ feed: CalendarFeedItem; synced_count: number; collisions_found: number }>('/api/calendar/feeds', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  syncCalendarFeed: (id: string, ics_text?: string) =>
    req<{ synced_count: number; collisions_found: number }>(`/api/calendar/feeds/${id}/sync`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(ics_text ? { ics_text } : {}),
    }),
  deleteCalendarFeed: (id: string) =>
    req<{ deleted: boolean; id: string; removed_events: number }>(`/api/calendar/feeds/${id}`, { method: 'DELETE' }),

  exportSession: () => req<Record<string, unknown>>('/api/session/export'),
  importSession: (bundle: Record<string, unknown>, replace = true) =>
    req<{ imported: Record<string, number>; session_id: string }>('/api/session/import', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bundle, replace }),
    }),

  getVoicePreference: () =>
    req<{ speaker: string; voices: Array<{ id: string; label: string; style: string }> }>('/api/voice/preference'),
  setVoicePreference: (speaker: string) =>
    req<{ speaker: string; voices: Array<{ id: string; label: string; style: string }> }>('/api/voice/preference', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ speaker }),
    }),
  previewVoice: (speaker: string, language_code = 'hi-IN') =>
    req<{
      speaker: string
      language_code: string
      audio_base64: string | null
      audio_format: string
      cached: boolean
    }>('/api/voice/preview', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ speaker, language_code }),
    }),
}
