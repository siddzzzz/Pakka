export interface LanguageInfo {
  code: string
  name: string
  native: string
  speaker: string
}

export interface PrismScores {
  hard: number
  soft: number
  filler: number
}

export interface Utterance {
  id: string
  timestamp_ist: string
  source_type: string
  stt_engine: string
  detected_lang: string
  transcript_text: string
  audio_purged: boolean
  classification: 'hard' | 'soft' | 'filler' | 'chatter' | 'question' | 'note' | 'none'
  prism_scores: PrismScores
}

export interface Commitment {
  id: string
  utterance_id?: string | null
  title: string
  direction: 'outbound' | 'inbound'
  counterparty?: string | null
  due_iso?: string | null
  status: 'scheduled' | 'soft_maybe' | 'filler_dropped' | 'completed' | 'circuit_broken'
  sincerity_prob: number
  deferral_count: number
  deferral_risk_prob: number
  collision_with_id?: string | null
  cowork_draft_text?: string | null
  cowork_draft_localized?: string | null
  localized_lang?: string | null
  gcal_url?: string | null
  whatsapp_url?: string | null
  ics_payload?: string | null
  reminder_sent: boolean
  created_at: string
}

export interface LedgerResponse {
  outbound: Commitment[]
  inbound: Commitment[]
  soft_maybe: Commitment[]
  completed: Commitment[]
  recent_utterances: Utterance[]
  audio_purged_count: number
  fillers_blocked_count: number
  chatter_ignored_count?: number
  collision_count: number
}

export interface FreeSlot {
  date: string
  start_min: number
  end_min: number
  start_iso: string
  label: string
}

export interface ResearchPack {
  category: string
  summary: string
  checklist: string[]
  docs_needed: string[]
  links: Array<{ label: string; url: string }>
  amount_inr: number | null
  upi_link: string | null
  mailto_link: string
  prep_doc_markdown?: string | null
  safety_note: string
}

export interface EmailStatus {
  configured: boolean
  host: string
  user_hint: string | null
}

export interface EmailScanResult {
  mode: string
  emails_scanned: number
  scheduled_count: number
  ignored_count: number
  items: Array<{
    subject: string
    sender: string
    outcome: 'scheduled' | 'ignored'
    commitments: string[]
  }>
}

export interface AssistantReply {
  question: string
  answer: string
  today_free_slots: FreeSlot[]
  tomorrow_free_slots: FreeSlot[]
  audio_base64: string | null
  audio_format: string
  research_pack?: ResearchPack | null
}

export interface NoteItem {
  id: string
  title: string
  content: string
  category: string
  created_at: string
}

export interface IngestResponse {
  utterance: Utterance
  commitments: Commitment[]
  notes?: NoteItem[]
  audio_purged: boolean
  bytes_saved: number
  events_emitted: Array<Record<string, unknown>>
  assistant_reply?: AssistantReply | null
}

export interface SarvamProductStatus {
  id: string
  name: string
  layer: 'core' | 'power'
  role: string
  file: string
  calls: number
  avg_latency_ms: number
  last_status: string
  last_model: string
}

export interface TelemetryEvent {
  id: string
  timestamp_ist: string
  product: string
  model: string
  operation: string
  latency_ms: number
  status: string
  detail: string
}

export interface TelemetrySummary {
  total_calls: number
  active_products: number
  total_products: number
  products: SarvamProductStatus[]
  recent_events: TelemetryEvent[]
}

export interface DebriefResponse {
  id: string
  date_ist: string
  summary_markdown: string
  spoken_script: string
  stats: {
    locked: number
    inbound: number
    soft_maybe: number
    fillers_blocked: number
    collisions: number
    completed: number
  }
  audio_base64: string | null
  audio_format: string
  tts_engine: string
  language_code: string
}

export interface BenchmarkResult {
  timestamp_ist: string
  commitment_title?: string
  transcript?: string
  models: Array<{
    model: string
    provider: string
    label?: string
    classification: string
    confidence: number
    rationale: string
    latency_ms: number
    status: string
  }>
  agreement?: string
}

export interface RaceModelResult {
  model: string
  provider: string
  classification: string
  confidence: number
  latency_ms: number
  status: string
  rationale?: string
  scores?: PrismScores
}

export interface RaceResult {
  timestamp_ist: string
  utterance: string
  prism: RaceModelResult
  token_factory_models: RaceModelResult[]
  avg_token_factory_ms: number
  speedup_multiplier: number
  agreement: string
  winner: string
}

export interface CoworkRunResult {
  output: string
  engine: string
  agent_name: string
  tools: string[]
  latency_ms: number
  status: string
  note?: string
}

export type MicState = 'OFF' | 'LISTENING_SILENCE' | 'SPEECH_ACTIVE' | 'MUTED' | 'FLUSHING'
