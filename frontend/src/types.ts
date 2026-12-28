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
  tone?: string | null
  social_scene?: string | null
  speak_decision?: string | null
  thought?: string | null
  prism_scores: PrismScores
}

export interface SubtaskItem {
  id: string
  text: string
  minutes: number
  done: boolean
}

export interface Commitment {
  id: string
  utterance_id?: string | null
  title: string
  direction: 'outbound' | 'inbound'
  counterparty?: string | null
  due_iso?: string | null
  end_iso?: string | null
  duration_minutes?: number
  status: 'scheduled' | 'soft_maybe' | 'filler_dropped' | 'completed' | 'circuit_broken'
  sincerity_prob: number
  deferral_count: number
  deferral_risk_prob: number
  deferral_history?: Array<{ reason: string; timestamp_ist: string; category: string }>
  proof_summary?: string | null
  proof_verified?: boolean
  accountability_friend?: string | null
  completed_at?: string | null
  subtasks?: SubtaskItem[]
  recurrence_rule?: 'daily' | 'weekdays' | 'weekly' | 'monthly' | null
  streak_count?: number
  pact_code?: string | null
  external_uid?: string | null
  protected_no_delay?: boolean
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

export interface AssistantAction {
  type: 'call' | 'whatsapp' | 'email' | 'link'
  label: string
  url: string
  meta?: string
}

export interface ContactItem {
  id: string
  name: string
  aliases: string
  phone: string
  email: string
  relation: string
  created_at: string
}

export interface AssistantReply {
  question: string
  answer: string
  intent?: string
  thought?: string
  tone?: string
  social_scene?: string
  speak_decision?: 'speak' | 'whisper_ui_only' | 'silent_shadow'
  speak_confidence?: number
  reply_language?: string
  tools_executed?: string[]
  should_speak?: boolean
  actions?: AssistantAction[]
  missing_contact?: { name: string; relation: string } | null
  saved_note?: NoteItem | null
  completed_commitments?: Array<{ id: string; title: string; due_iso?: string | null }>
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
  ignored?: boolean
  reason?: string
  utterance: Utterance | null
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

export interface TrustCounterparty {
  counterparty: string
  direction: string
  total: number
  completed: number
  overdue: number
  deferrals: number
  score: number
  buffer_tip: string
}

export interface TrustMemoryResponse {
  self_promise_score: number
  self_total: number
  self_completed: number
  self_deferred: number
  self_tip: string
  categories: Array<{ category: string; total: number; completed: number; deferred: number }>
  time_slots: Array<{ slot: string; total: number; completed: number; deferred: number; slip_rate_pct: number }>
  counterparties: TrustCounterparty[]
  private_note: string
}

export interface ExcusesMirrorResponse {
  total_excuses: number
  top_category: string | null
  mirror_line: string
  patterns: Array<{ pattern: string; label: string; count: number; counter_move: string }>
  top_phrases: Array<{ phrase: string; count: number }>
  recent: Array<{ task: string; reason: string; pattern: string; category: string; timestamp_ist: string }>
}

export interface MorningTriageResponse {
  date_ist: string
  cap: number
  today_count: number
  needs_triage: boolean
  protected_ids: string[]
  suggested_keep_ids: string[]
  items: Commitment[]
}

export interface IfThenRuleItem {
  id: string
  trigger_phrase: string
  trigger_type: 'context' | 'salary' | 'gap' | 'routine'
  action_text: string
  counterparty?: string | null
  active: boolean
  last_triggered_at?: string | null
  created_at: string
}

export interface GapSuggestionResponse {
  in_gap_now: boolean
  free_minutes: number
  gap_label: string
  suggestion: Commitment | null
}

export interface CustomToolItem {
  id: string
  name: string
  description: string
  tool_kind: 'python_sandbox' | 'url_template'
  parameters: Record<string, unknown>
  code: string
  url_template: string
  trigger_event?: 'manual' | 'on_defer' | 'on_complete' | 'on_morning'
  usage_count: number
  last_error?: string | null
  created_at: string
  updated_at: string
}

export interface ProcrastinationWarning {
  warn: boolean
  bucket: string
  message: string
  suggested_due_iso: string
  suggested_bucket: string
}

export interface ChronotypeBucket {
  key: 'morning' | 'afternoon' | 'evening' | 'night'
  label: string
  range: string
  total: number
  completed: number
  deferred: number
  completion_rate: number | null
  risk_level: 'peak' | 'steady' | 'danger'
}

export interface ChronotypeResponse {
  buckets: ChronotypeBucket[]
  peak_bucket: string | null
  danger_bucket: string | null
  insight: string
}

export interface CalendarFeedItem {
  id: string
  name: string
  url: string
  last_synced_at?: string | null
  event_count: number
  created_at: string
}

export interface PactCardData {
  pact_code: string
  share_url?: string
  title: string
  due_iso?: string | null
  due_label?: string
  counterparty: string
  status: string
  proof_verified: boolean
  streak_count: number
  duration_minutes?: number
  subtasks_total?: number
  subtasks_done?: number
  completed_at?: string | null
  whatsapp_url?: string
}

export interface DiagnoseResponse {
  blocker: 'too_big' | 'low_energy' | 'perfectionism' | 'waiting_on_other'
  headline: string
  message: string
  subtasks: SubtaskItem[]
  first_step: string
  prompt?: string | null
  draft_text?: string | null
  whatsapp_url?: string | null
  suggested_slot?: FreeSlot | null
}

export type MicState = 'OFF' | 'LISTENING_SILENCE' | 'SPEECH_ACTIVE' | 'MUTED' | 'FLUSHING'
