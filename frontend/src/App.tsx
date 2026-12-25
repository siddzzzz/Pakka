import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import { AmbientCapture } from './components/AmbientCapture'
import { BenchmarkModal } from './components/BenchmarkModal'
import { CalendarView } from './components/CalendarView'
import { CircuitBreakerModal } from './components/CircuitBreakerModal'
import { EveningDebriefModal } from './components/EveningDebriefModal'
import { PrismStream } from './components/PrismStream'
import { PromiseLedger } from './components/PromiseLedger'
import { SarvamStackView } from './components/SarvamStackView'
import { TopControlBar, type WorkspaceTab } from './components/TopControlBar'
import type {
  BenchmarkResult,
  Commitment,
  LanguageInfo,
  LedgerResponse,
  MicState,
  TelemetrySummary,
} from './types'
import { encodeWavFromChunks } from './utils/audio'

const RMS_THRESHOLD = 0.018
const SPEECH_TRIGGER_MS = 300
const SILENCE_FLUSH_MS = 2000
const SOFT_MAX_SPEECH_MS = 20000
const SHORT_PAUSE_MS = 450
const MAX_SPEECH_MS = 29000
const PRE_BUFFER_SECONDS = 1.5

export default function App() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('live')
  const [ledger, setLedger] = useState<LedgerResponse>({
    outbound: [],
    inbound: [],
    soft_maybe: [],
    completed: [],
    recent_utterances: [],
    audio_purged_count: 0,
    fillers_blocked_count: 0,
    chatter_ignored_count: 0,
    collision_count: 0,
  })
  const [languages, setLanguages] = useState<LanguageInfo[]>([
    { code: 'hi-IN', name: 'Hindi', native: 'हिन्दी', speaker: 'shubh' },
    { code: 'en-IN', name: 'English (IN)', native: 'English', speaker: 'shubh' },
  ])
  const [selectedLang, setSelectedLang] = useState('hi-IN')
  const [sttMode, setSttMode] = useState<'dictate' | 'saaras'>('dictate')
  const [telemetry, setTelemetry] = useState<TelemetrySummary | null>(null)
  const [showDebrief, setShowDebrief] = useState(false)
  const [circuitTarget, setCircuitTarget] = useState<Commitment | null>(null)
  const [benchmarkOpen, setBenchmarkOpen] = useState(false)
  const [benchmarkLoading, setBenchmarkLoading] = useState(false)
  const [benchmarkResult, setBenchmarkResult] = useState<BenchmarkResult | null>(null)

  const [busy, setBusy] = useState(false)
  const [isReplaying, setIsReplaying] = useState(false)
  const [toast, setToast] = useState<{ text: string; tone: 'emerald' | 'amber' | 'crimson' | 'neutral' } | null>(null)
  const [wsConnected, setWsConnected] = useState(false)

  // Always-on VAD state
  const [micState, setMicState] = useState<MicState>('OFF')
  const micStateRef = useRef<MicState>('OFF')
  const waveformRef = useRef<HTMLCanvasElement>(null)
  const mediaStreamRef = useRef<MediaStream | null>(null)
  const audioCtxRef = useRef<AudioContext | null>(null)
  const processorRef = useRef<ScriptProcessorNode | null>(null)
  const mutedRef = useRef(false)
  const preBufferRef = useRef<Float32Array[]>([])
  const preBufferSamplesRef = useRef(0)
  const activeChunksRef = useRef<Float32Array[]>([])
  const speechAboveSinceRef = useRef<number | null>(null)
  const speechStartRef = useRef<number | null>(null)
  const silenceSinceRef = useRef<number | null>(null)
  const selectedLangRef = useRef(selectedLang)
  const sttModeRef = useRef(sttMode)

  useEffect(() => {
    selectedLangRef.current = selectedLang
  }, [selectedLang])
  useEffect(() => {
    sttModeRef.current = sttMode
  }, [sttMode])
  useEffect(() => {
    micStateRef.current = micState
  }, [micState])

  const notify = useCallback((text: string, tone: 'emerald' | 'amber' | 'crimson' | 'neutral' = 'neutral') => {
    setToast({ text, tone })
    window.setTimeout(() => setToast((prev) => (prev?.text === text ? null : prev)), 4500)
  }, [])

  const refreshAll = useCallback(async () => {
    try {
      const [led, tel] = await Promise.all([api.ledger(), api.telemetry()])
      setLedger(led)
      setTelemetry(tel)
    } catch {
      // backend may still be booting
    }
  }, [])

  useEffect(() => {
    api
      .languages()
      .then((res) => {
        setLanguages(res.languages)
        if (res.default) setSelectedLang(res.default)
      })
      .catch(() => {})
    refreshAll()
  }, [refreshAll])

  // WebSocket live event stream
  useEffect(() => {
    let closed = false
    let ws: WebSocket | null = null
    let retryTimer: number | null = null

    function connect() {
      if (closed) return
      const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
      const url = `${proto}://${window.location.host}/ws/events`
      ws = new WebSocket(url)
      ws.onopen = () => setWsConnected(true)
      ws.onclose = () => {
        setWsConnected(false)
        if (!closed) retryTimer = window.setTimeout(connect, 3000)
      }
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.type === 'CIRCUIT_BREAKER_TRIGGERED' && msg.commitment) {
            setCircuitTarget(msg.commitment)
            notify(`CIRCUIT BREAKER: "${msg.commitment.title}" deferred twice.`, 'crimson')
            refreshAll()
          } else if (msg.type === 'COLLISION_DETECTED' && msg.commitment) {
            notify(`COLLISION DETECTED: ${msg.commitment.title}`, 'crimson')
            refreshAll()
          } else if (msg.type === 'REMINDER_FIRED' && msg.commitment) {
            notify(`REMINDER: ${msg.commitment.title} (${msg.minutes_until_due}m)`, 'amber')
          } else if (msg.type === 'INGEST_UPDATE') {
            refreshAll()
          }
        } catch {
          // ignore
        }
      }
    }

    connect()
    return () => {
      closed = true
      if (retryTimer) window.clearTimeout(retryTimer)
      ws?.close()
    }
  }, [notify, refreshAll])

  const toggleMute = useCallback(() => {
    if (micStateRef.current === 'OFF') return
    mutedRef.current = !mutedRef.current
    setMicState(mutedRef.current ? 'MUTED' : 'LISTENING_SILENCE')
    notify(mutedRef.current ? 'Privacy pause ON.' : 'Listening armed.', mutedRef.current ? 'amber' : 'emerald')
  }, [notify])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.code !== 'Space') return
      const tag = (e.target as HTMLElement | null)?.tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return
      if (micStateRef.current === 'OFF') return
      e.preventDefault()
      toggleMute()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [toggleMute])

  const drawWaveform = useCallback((rms: number, state: MicState) => {
    const canvas = waveformRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    const w = canvas.width
    const h = canvas.height
    ctx.fillStyle = '#080808'
    ctx.fillRect(0, 0, w, h)

    const color =
      state === 'SPEECH_ACTIVE'
        ? '#EF4444'
        : state === 'LISTENING_SILENCE'
          ? '#10B981'
          : state === 'MUTED'
            ? '#F59E0B'
            : '#404040'

    const mid = h / 2
    const amp = state === 'OFF' || state === 'MUTED' ? 1 : Math.min(mid - 2, Math.max(1.5, rms * 180))
    ctx.strokeStyle = color
    ctx.lineWidth = 1.5
    ctx.beginPath()
    const bars = 16
    for (let i = 0; i < bars; i++) {
      const x = (i / (bars - 1)) * w
      const jitter = Math.sin(Date.now() * 0.015 + i * 0.9) * amp
      if (i === 0) ctx.moveTo(x, mid + jitter)
      else ctx.lineTo(x, mid + jitter)
    }
    ctx.stroke()
  }, [])

  const stopMic = useCallback(() => {
    processorRef.current?.disconnect()
    processorRef.current = null
    audioCtxRef.current?.close().catch(() => {})
    audioCtxRef.current = null
    mediaStreamRef.current?.getTracks().forEach((t) => t.stop())
    mediaStreamRef.current = null
    preBufferRef.current = []
    preBufferSamplesRef.current = 0
    activeChunksRef.current = []
    mutedRef.current = false
    setMicState('OFF')
    drawWaveform(0, 'OFF')
  }, [drawWaveform])

  const startMic = useCallback(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      mediaStreamRef.current = stream
      const ctx = new AudioContext()
      audioCtxRef.current = ctx
      const source = ctx.createMediaStreamSource(stream)
      const processor = ctx.createScriptProcessor(4096, 1, 1)
      processorRef.current = processor

      const maxPreSamples = Math.floor(ctx.sampleRate * PRE_BUFFER_SECONDS)

      processor.onaudioprocess = (ev) => {
        const input = ev.inputBuffer.getChannelData(0)
        const copy = new Float32Array(input.length)
        copy.set(input)

        if (mutedRef.current) {
          drawWaveform(0, 'MUTED')
          return
        }

        let sum = 0
        for (let i = 0; i < copy.length; i++) sum += copy[i] * copy[i]
        const rms = Math.sqrt(sum / copy.length)
        const now = performance.now()
        const isVoice = rms >= RMS_THRESHOLD

        if (micStateRef.current === 'LISTENING_SILENCE') {
          preBufferRef.current.push(copy)
          preBufferSamplesRef.current += copy.length
          while (preBufferSamplesRef.current > maxPreSamples && preBufferRef.current.length > 1) {
            const dropped = preBufferRef.current.shift()
            if (dropped) preBufferSamplesRef.current -= dropped.length
          }

          if (isVoice) {
            if (speechAboveSinceRef.current === null) speechAboveSinceRef.current = now
            if (now - speechAboveSinceRef.current >= SPEECH_TRIGGER_MS) {
              activeChunksRef.current = [...preBufferRef.current]
              preBufferRef.current = []
              preBufferSamplesRef.current = 0
              speechStartRef.current = now
              silenceSinceRef.current = null
              setMicState('SPEECH_ACTIVE')
            }
          } else {
            speechAboveSinceRef.current = null
          }
          drawWaveform(rms, 'LISTENING_SILENCE')
        } else if (micStateRef.current === 'SPEECH_ACTIVE') {
          activeChunksRef.current.push(copy)
          if (isVoice) {
            silenceSinceRef.current = null
          } else if (silenceSinceRef.current === null) {
            silenceSinceRef.current = now
          }

          const silenceElapsed = silenceSinceRef.current ? now - silenceSinceRef.current : 0
          const speechElapsed = speechStartRef.current ? now - speechStartRef.current : 0
          drawWaveform(rms, 'SPEECH_ACTIVE')

          const shouldFlush =
            silenceElapsed >= SILENCE_FLUSH_MS ||
            (speechElapsed >= SOFT_MAX_SPEECH_MS && silenceElapsed >= SHORT_PAUSE_MS) ||
            speechElapsed >= MAX_SPEECH_MS

          if (shouldFlush) {
            const chunks = activeChunksRef.current
            activeChunksRef.current = []
            speechStartRef.current = null
            silenceSinceRef.current = null
            speechAboveSinceRef.current = null
            setMicState('LISTENING_SILENCE')

            const wavBlob = encodeWavFromChunks(chunks, ctx.sampleRate, 16000)
            api
              .ingestAudio(wavBlob, sttModeRef.current, selectedLangRef.current)
              .then((res) => {
                const c = res.utterance.classification
                notify(
                  c === 'chatter'
                    ? 'AUDIO PURGED (0B) · Ignored normal chat'
                    : `AUDIO PURGED (0B) · ${c.toUpperCase()}`,
                  c === 'hard' ? 'emerald' : c === 'soft' ? 'amber' : 'neutral',
                )
                refreshAll()
              })
              .catch((err) => notify(`Audio error: ${err.message}`, 'crimson'))
          }
        }
      }

      source.connect(processor)
      processor.connect(ctx.destination)
      mutedRef.current = false
      setMicState('LISTENING_SILENCE')
      notify('Listening armed — zero network calls during silence.', 'emerald')
    } catch (err) {
      notify(`Mic unavailable: ${err instanceof Error ? err.message : 'permission denied'}`, 'crimson')
    }
  }, [drawWaveform, notify, refreshAll])

  const handleToggleMic = () => {
    if (micState === 'OFF') startMic()
    else stopMic()
  }

  useEffect(() => () => stopMic(), [stopMic])

  const handleSendText = async (text: string) => {
    setBusy(true)
    try {
      const res = await api.ingestText(text, selectedLang)
      const c = res.utterance.classification
      notify(
        c === 'chatter'
          ? 'Ignored — pure normal conversation (0 promises added).'
          : c === 'filler'
            ? 'Filtered out polite filler.'
            : `Extracted ${res.commitments.length} commitment(s) → ${c.toUpperCase()}`,
        c === 'hard' ? 'emerald' : c === 'soft' ? 'amber' : 'neutral',
      )
      await refreshAll()
    } catch (err) {
      notify(`Error: ${err instanceof Error ? err.message : 'failed'}`, 'crimson')
    } finally {
      setBusy(false)
    }
  }

  const handleUploadDoc = async (file: File) => {
    setBusy(true)
    notify(`Parsing "${file.name}" with Sarvam Document AI…`, 'neutral')
    try {
      await api.ingestDocument(file, selectedLang)
      notify(`Document parsed: ${file.name}`, 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Document AI error: ${err instanceof Error ? err.message : 'failed'}`, 'crimson')
    } finally {
      setBusy(false)
    }
  }

  const handleRunReplay = async () => {
    setIsReplaying(true)
    setActiveTab('live')
    notify('Replaying 5 realistic moments through live Sarvam APIs…', 'neutral')
    try {
      const res = await api.runDemoReplay(true, false)
      notify(`Replay done — ${res.steps_completed} moments processed. Check Calendar tab for collisions!`, 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Replay error: ${err instanceof Error ? err.message : 'failed'}`, 'crimson')
    } finally {
      setIsReplaying(false)
    }
  }

  const handleConfirm = async (id: string) => {
    await api.confirmCommitment(id)
    notify('Locked into calendar & ledger with Cowork draft.', 'emerald')
    await refreshAll()
  }

  const handleComplete = async (id: string) => {
    await api.completeCommitment(id)
    notify('Marked complete.', 'emerald')
    await refreshAll()
  }

  const handleDefer = async (id: string) => {
    const res = await api.deferCommitment(id, 'Kal dekhta hoon, abhi mood nahi hai.')
    if (res.circuit_breaker_triggered) {
      setCircuitTarget(res.commitment)
      notify('CIRCUIT BREAKER TRIGGERED — reschedule refused!', 'crimson')
    } else {
      notify(`Deferred (${res.commitment.deferral_count}×). Loop risk: ${Math.round(res.deferral_risk_prob * 100)}%`, 'amber')
    }
    await refreshAll()
  }

  const handleTranslate = async (id: string, lang: string) => {
    try {
      await api.translateDraft(id, lang)
      notify(`Translated draft to ${lang} via Mayura.`, 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Translate error: ${err instanceof Error ? err.message : 'failed'}`, 'crimson')
    }
  }

  const handleVerify = async (c: Commitment) => {
    setBenchmarkOpen(true)
    setBenchmarkLoading(true)
    setBenchmarkResult(null)
    try {
      const res = await api.verifyCommitment(c.id)
      setBenchmarkResult(res)
      await refreshAll()
    } catch (err) {
      notify(`Token Factory error: ${err instanceof Error ? err.message : 'failed'}`, 'crimson')
      setBenchmarkOpen(false)
    } finally {
      setBenchmarkLoading(false)
    }
  }

  const allScheduled = [...ledger.outbound, ...ledger.inbound]
  const allCalendarItems = [...ledger.outbound, ...ledger.inbound, ...ledger.soft_maybe]

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-black text-white">
      <TopControlBar
        activeTab={activeTab}
        onSelectTab={(t) => {
          setActiveTab(t)
          if (t === 'stack') refreshAll()
        }}
        scheduledCount={allCalendarItems.length}
        collisionCount={ledger.collision_count}
        micState={micState}
        onToggleMic={handleToggleMic}
        onToggleMute={toggleMute}
        audioPurgedCount={ledger.audio_purged_count}
        languages={languages}
        selectedLang={selectedLang}
        onSelectLang={setSelectedLang}
        onRunReplay={handleRunReplay}
        isReplaying={isReplaying}
        onOpenDebrief={() => setShowDebrief(true)}
        activeProducts={telemetry?.active_products ?? 0}
        totalProducts={telemetry?.total_products ?? 11}
        wsConnected={wsConnected}
        waveformRef={waveformRef}
      />

      {toast && (
        <div
          className={`border-b px-4 py-1.5 font-mono text-[11px] uppercase tracking-wider ${
            toast.tone === 'emerald'
              ? 'border-[#10B981]/50 bg-[#10B981]/10 text-[#10B981]'
              : toast.tone === 'amber'
                ? 'border-[#F59E0B]/50 bg-[#F59E0B]/10 text-[#F59E0B]'
                : toast.tone === 'crimson'
                  ? 'border-[#EF4444]/60 bg-[#EF4444]/15 text-[#EF4444]'
                  : 'border-[#262626] bg-[#111111] text-[#D4D4D4]'
          }`}
        >
          <div className="mx-auto max-w-[1440px]">{toast.text}</div>
        </div>
      )}

      {/* Focused Single-View Workspace */}
      <main className="min-h-0 flex-1 overflow-hidden">
        {activeTab === 'live' && (
          <div className="mx-auto grid h-full min-h-0 w-full max-w-[1440px] grid-cols-1 overflow-hidden lg:grid-cols-2">
            <PrismStream utterances={ledger.recent_utterances} />
            <PromiseLedger
              outbound={ledger.outbound}
              inbound={ledger.inbound}
              softMaybe={ledger.soft_maybe}
              languages={languages}
              selectedLang={selectedLang}
              onConfirm={handleConfirm}
              onComplete={handleComplete}
              onDefer={handleDefer}
              onTranslate={handleTranslate}
              onOpenCircuitBreaker={(c) => setCircuitTarget(c)}
              onVerify={handleVerify}
            />
          </div>
        )}

        {activeTab === 'calendar' && (
          <CalendarView
            commitments={allCalendarItems}
            languages={languages}
            selectedLang={selectedLang}
            onConfirm={handleConfirm}
            onComplete={handleComplete}
            onDefer={handleDefer}
            onTranslate={handleTranslate}
            onOpenCircuitBreaker={(c) => setCircuitTarget(c)}
            onVerify={handleVerify}
          />
        )}

        {activeTab === 'stack' && <SarvamStackView telemetry={telemetry} onRefresh={refreshAll} />}
      </main>

      <AmbientCapture
        onSendText={handleSendText}
        onUploadDoc={handleUploadDoc}
        busy={busy}
        selectedLang={selectedLang}
        sttMode={sttMode}
        onToggleSttMode={() => setSttMode((m) => (m === 'dictate' ? 'saaras' : 'dictate'))}
      />

      {circuitTarget && (
        <CircuitBreakerModal
          commitment={circuitTarget}
          languageCode={selectedLang}
          onClose={() => setCircuitTarget(null)}
          onUpdated={() => refreshAll()}
        />
      )}

      {showDebrief && (
        <EveningDebriefModal
          languages={languages}
          defaultLang={selectedLang}
          onClose={() => setShowDebrief(false)}
        />
      )}

      {benchmarkOpen && (
        <BenchmarkModal
          result={benchmarkResult}
          loading={benchmarkLoading}
          onClose={() => setBenchmarkOpen(false)}
        />
      )}
    </div>
  )
}
