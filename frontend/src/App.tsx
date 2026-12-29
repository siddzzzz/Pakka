import { useCallback, useEffect, useRef, useState } from 'react'
import { API_BASE, api, getSessionId } from './api'
import { AmbientCapture } from './components/AmbientCapture'
import { BenchmarkModal } from './components/BenchmarkModal'
import { CalendarView } from './components/CalendarView'
import { CircuitBreakerModal } from './components/CircuitBreakerModal'
import { FocusRoomModal } from './components/FocusRoomModal'
import { HabitInsightsPanel } from './components/HabitInsightsPanel'
import { HowToUseModal } from './components/HowToUseModal'
import type { MochiMood } from './components/MochiAvatar'
import { MorningTriageModal } from './components/MorningTriageModal'
import { PactModal, PublicPactView } from './components/PactModal'
import { PrismStream } from './components/PrismStream'
import { PromiseLedger } from './components/PromiseLedger'
import { SarvamStackView } from './components/SarvamStackView'
import { SavedNotes } from './components/SavedNotes'
import { TopControlBar, type DevClockState, type WorkspaceTab } from './components/TopControlBar'
import type {
  AssistantReply,
  BenchmarkResult,
  Commitment,
  LanguageInfo,
  LedgerResponse,
  MicState,
  MorningTriageResponse,
  NoteItem,
  TelemetrySummary,
} from './types'
import { encodeWavFromChunks, isAudioPlaying, playBase64Audio, unlockAudio } from './utils/audio'
import {
  getNotificationPermission,
  playGentleChime,
  requestNotificationPermission,
  sendDesktopNotification,
  type NotifPermission,
} from './utils/notifications'
import { buildOfflinePreviewState } from './utils/offlinePreview'

const RMS_THRESHOLD = 0.018
const SPEECH_TRIGGER_MS = 300
const SILENCE_FLUSH_MS = 2000
const SOFT_MAX_SPEECH_MS = 20000
const SHORT_PAUSE_MS = 450
const MAX_SPEECH_MS = 29000
const PRE_BUFFER_SECONDS = 1.5

export default function App() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('live')
  const [insightsTab, setInsightsTab] = useState<'habits' | 'tools' | 'voice'>('habits')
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
  const [sttMode, setSttMode] = useState<'auto' | 'dictate' | 'saaras'>('auto')
  const [telemetry, setTelemetry] = useState<TelemetrySummary | null>(null)
  const [notes, setNotes] = useState<NoteItem[]>([])
  const [circuitTarget, setCircuitTarget] = useState<Commitment | null>(null)
  const [focusTarget, setFocusTarget] = useState<Commitment | null>(null)
  const [pactTarget, setPactTarget] = useState<Commitment | null>(null)
  const [notifPerm, setNotifPerm] = useState<NotifPermission>(() => getNotificationPermission())
  const [undoDelete, setUndoDelete] = useState<Commitment | null>(null)
  const [benchmarkOpen, setBenchmarkOpen] = useState(false)
  const [benchmarkLoading, setBenchmarkLoading] = useState(false)
  const [benchmarkResult, setBenchmarkResult] = useState<BenchmarkResult | null>(null)

  const [busy, setBusy] = useState(false)
  const [isReplaying, setIsReplaying] = useState(false)
  const [showHowToUse, setShowHowToUse] = useState(() => {
    try {
      return window.localStorage.getItem('pakka_onboarding_seen') !== '1'
    } catch {
      return false
    }
  })
  const dismissHowToUse = useCallback(() => {
    setShowHowToUse(false)
    try {
      window.localStorage.setItem('pakka_onboarding_seen', '1')
      window.localStorage.setItem('pakka_guide_dismissed', '1')
    } catch {
      // ignore
    }
  }, [])
  const [assistantReply, setAssistantReply] = useState<AssistantReply | null>(null)
  const [lastTranscript, setLastTranscript] = useState<{ text: string; outcome: string; source: 'voice' | 'text' } | null>(null)
  const [resolvingId, setResolvingId] = useState<string | null>(null)
  const [toast, setToast] = useState<{ text: string; tone: 'emerald' | 'amber' | 'coral' | 'neutral' } | null>(null)
  const [wsConnected, setWsConnected] = useState(false)
  const [backendStatus, setBackendStatus] = useState<'checking' | 'online' | 'waking'>('checking')
  const [previewActive, setPreviewActive] = useState(false)
  const [morningTriage, setMorningTriage] = useState<MorningTriageResponse | null>(null)
  const [triageOpen, setTriageOpen] = useState(false)
  const [insightsTick, setInsightsTick] = useState(0)
  const [devClock, setDevClock] = useState<DevClockState | null>(null)
  const [clockTick, setClockTick] = useState(0)

  const clockOffsetMs = (() => {
    if (!devClock?.effective_ist || !devClock.simulated) return 0
    const eff = Date.parse(devClock.effective_ist)
    const real = devClock.real_ist ? Date.parse(devClock.real_ist) : Date.now()
    if (Number.isNaN(eff) || Number.isNaN(real)) return 0
    return eff - real
  })()

  useEffect(() => {
    const id = window.setInterval(() => setClockTick((t) => t + 1), 15000)
    return () => window.clearInterval(id)
  }, [])

  const nowDate = new Date(Date.now() + clockOffsetMs + clockTick * 0)

  // Always-on pause-aware VAD state
  const [micState, setMicState] = useState<MicState>('OFF')
  const micStateRef = useRef<MicState>('OFF')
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

  const notify = useCallback((text: string, tone: 'emerald' | 'amber' | 'coral' | 'neutral' = 'neutral') => {
    setToast({ text, tone })
    window.setTimeout(() => setToast((prev) => (prev?.text === text ? null : prev)), 4000)
  }, [])

  const activeTabRef = useRef<WorkspaceTab>('live')
  useEffect(() => {
    activeTabRef.current = activeTab
  }, [activeTab])

  const refreshAll = useCallback(async (includeTelemetry = false) => {
    try {
      const wantTel = includeTelemetry || activeTabRef.current === 'stack'
      if (wantTel) {
        const [led, tel, nt, tr, clk] = await Promise.all([api.ledger(), api.telemetry(), api.notes(), api.morningTriage(3), api.devClock()])
        setLedger(led)
        setTelemetry(tel)
        setNotes(nt.notes || [])
        setMorningTriage(tr)
        setDevClock(clk)
      } else {
        const [led, nt, tr, clk] = await Promise.all([api.ledger(), api.notes(), api.morningTriage(3), api.devClock()])
        setLedger(led)
        setNotes(nt.notes || [])
        setMorningTriage(tr)
        setDevClock(clk)
      }
      setInsightsTick((k) => k + 1)
      setBackendStatus('online')
      setPreviewActive(false)
    } catch {
      // backend may still be starting
    }
  }, [])

  useEffect(() => {
    let cancelled = false
    const wakeTimer = window.setTimeout(() => {
      if (!cancelled) {
        setBackendStatus((prev) => (prev === 'online' ? 'online' : 'waking'))
      }
    }, 2500)

    api
      .health()
      .then(() => {
        if (!cancelled) setBackendStatus('online')
      })
      .catch(() => {
        if (!cancelled) setBackendStatus('waking')
      })

    api
      .languages()
      .then((res) => {
        setLanguages(res.languages)
        if (res.default) setSelectedLang(res.default)
      })
      .catch(() => {})
    try {
      const savedVoice = window.localStorage.getItem('pakka_bulbul_voice')
      if (savedVoice) api.setVoicePreference(savedVoice).catch(() => {})
    } catch {
      // ignore
    }
    refreshAll(true)

    return () => {
      cancelled = true
      window.clearTimeout(wakeTimer)
    }
  }, [refreshAll])

  const handleLoadOfflinePreview = () => {
    const sample = buildOfflinePreviewState()
    setLedger(sample.ledger)
    setNotes(sample.notes)
    setPreviewActive(true)
    notify('Instant preview loaded — live server syncs automatically once awake', 'neutral')
  }

  // WebSocket live event stream (with exponential backoff & hidden-tab pause for low bandwidth)
  useEffect(() => {
    let closed = false
    let ws: WebSocket | null = null
    let retryTimer: number | null = null
    let backoffMs = 3000

    function connect() {
      if (closed || document.hidden) return
      const wsBase = API_BASE
        ? API_BASE.replace(/^http/, 'ws')
        : `${window.location.protocol === 'https:' ? 'wss' : 'ws'}://${window.location.host}`
      ws = new WebSocket(`${wsBase}/ws/events?session_id=${encodeURIComponent(getSessionId())}`)
      ws.onopen = () => {
        setWsConnected(true)
        backoffMs = 3000
      }
      ws.onclose = () => {
        setWsConnected(false)
        if (!closed && !document.hidden) {
          retryTimer = window.setTimeout(connect, backoffMs)
          backoffMs = Math.min(20000, backoffMs * 2)
        }
      }
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          if (msg.type === 'CIRCUIT_BREAKER_TRIGGERED' && msg.commitment) {
            setCircuitTarget(msg.commitment)
            notify(`Time for a 60s reset on "${msg.commitment.title}"`, 'coral')
            refreshAll()
          } else if (msg.type === 'COLLISION_DETECTED' && msg.commitment) {
            notify(msg.spoken_alert || `Schedule conflict spotted: ${msg.commitment.title}`, 'coral')
            if (msg.audio_base64) {
              playBase64Audio(msg.audio_base64, msg.audio_format || 'wav')
            }
            refreshAll()
          } else if (msg.type === 'RESCHEDULED' && msg.commitment) {
            notify(`Rescheduled: ${msg.commitment.title}`, 'emerald')
            refreshAll()
          } else if (msg.type === 'REMINDER_FIRED' && msg.commitment) {
            const label = `Coming up: ${msg.commitment.title}`
            notify(label, 'amber')
            playGentleChime('reminder')
            sendDesktopNotification('Pakka Reminder', msg.commitment.title)
          } else if (msg.type === 'INGEST_UPDATE') {
            refreshAll()
          }
        } catch {
          // ignore
        }
      }
    }

    const onVisibility = () => {
      if (!document.hidden && (!ws || ws.readyState === WebSocket.CLOSED)) {
        backoffMs = 3000
        connect()
      }
    }
    document.addEventListener('visibilitychange', onVisibility)

    connect()
    return () => {
      closed = true
      document.removeEventListener('visibilitychange', onVisibility)
      if (retryTimer) window.clearTimeout(retryTimer)
      ws?.close()
    }
  }, [notify, refreshAll])

  const toggleMute = useCallback(() => {
    if (micStateRef.current === 'OFF') return
    mutedRef.current = !mutedRef.current
    setMicState(mutedRef.current ? 'MUTED' : 'LISTENING_SILENCE')
    notify(mutedRef.current ? 'Mic paused for privacy' : 'Listening again', mutedRef.current ? 'amber' : 'emerald')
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
  }, [])

  const startMic = useCallback(async () => {
    unlockAudio()
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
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

        if (mutedRef.current || isAudioPlaying()) {
          // Pause intake while muted OR while Pakka's own Bulbul voice is speaking (prevents self-echo loop)
          speechAboveSinceRef.current = null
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
        } else if (micStateRef.current === 'SPEECH_ACTIVE') {
          activeChunksRef.current.push(copy)
          if (isVoice) {
            silenceSinceRef.current = null
          } else if (silenceSinceRef.current === null) {
            silenceSinceRef.current = now
          }

          const silenceElapsed = silenceSinceRef.current ? now - silenceSinceRef.current : 0
          const speechElapsed = speechStartRef.current ? now - speechStartRef.current : 0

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
                if (res.ignored || !res.utterance) return
                const c = res.utterance.classification
                const colEv = res.events_emitted.find((e) => e.type === 'COLLISION_DETECTED')
                setLastTranscript({
                  text: res.utterance.transcript_text,
                  source: 'voice',
                  outcome: res.assistant_reply
                    ? 'Answered'
                    : colEv
                      ? 'Overlap spotted'
                      : c === 'chatter'
                        ? 'Chat skipped'
                        : c === 'filler'
                          ? 'Filler skipped'
                          : c === 'note'
                            ? 'Saved note'
                            : res.events_emitted.some((e) => e.type === 'RESCHEDULED')
                              ? 'Rescheduled'
                              : `Added ${res.commitments.length}`,
                })
                if (res.assistant_reply) {
                  setAssistantReply(res.assistant_reply)
                  if (res.assistant_reply.audio_base64) {
                    playBase64Audio(res.assistant_reply.audio_base64, res.assistant_reply.audio_format || 'mp3', {
                      onBlocked: () => notify('Audio blocked by browser — tap the speaker icon to hear Pakka', 'amber'),
                    })
                  }
                  notify('Answered from your live schedule · Audio wiped', 'emerald')
                } else if (colEv) {
                  if (typeof colEv.audio_base64 === 'string') {
                    playBase64Audio(colEv.audio_base64, String(colEv.audio_format || 'wav'))
                  }
                  notify(String(colEv.spoken_alert || 'Schedule overlap detected!'), 'coral')
                } else {
                  notify(
                    c === 'chatter'
                      ? 'Casual chat ignored · Audio wiped'
                      : c === 'filler'
                        ? 'Polite filler filtered · Audio wiped'
                        : res.events_emitted.some((e) => e.type === 'RESCHEDULED')
                          ? 'Plan updated & rescheduled · Audio wiped'
                          : `Caught ${res.commitments.length} item${res.commitments.length === 1 ? '' : 's'} · Audio wiped`,
                    c === 'hard' ? 'emerald' : c === 'soft' ? 'amber' : 'neutral',
                  )
                }
                refreshAll()
              })
              .catch((err) => {
                const raw = err instanceof Error ? err.message : ''
                const friendly = /500|502|503|504|failed to fetch|network/i.test(raw)
                  ? 'Server is waking up or busy right now — tap Demo to explore, or try speaking again shortly.'
                  : `Couldn't process that clip — please try again.`
                notify(friendly, 'amber')
              })
          }
        }
      }

      source.connect(processor)
      processor.connect(ctx.destination)
      mutedRef.current = false
      setMicState('LISTENING_SILENCE')
      notify('Listening quietly — nothing saved to disk', 'emerald')
    } catch (err) {
      notify(`Mic unavailable: ${err instanceof Error ? err.message : 'permission denied'}`, 'coral')
    }
  }, [notify, refreshAll])

  const handleToggleMic = () => {
    if (micState === 'OFF') startMic()
    else stopMic()
  }

  useEffect(() => () => stopMic(), [stopMic])

  const handleSendText = async (text: string) => {
    unlockAudio()
    setBusy(true)
    try {
      const res = await api.ingestText(text, selectedLang)
      if (res.ignored || !res.utterance) {
        notify('Ignored empty text', 'neutral')
        return
      }
      const c = res.utterance.classification
      const colEv = res.events_emitted.find((e) => e.type === 'COLLISION_DETECTED')
      setLastTranscript({
        text: res.utterance.transcript_text || text,
        source: 'text',
        outcome: res.assistant_reply
          ? 'Answered'
          : colEv
            ? 'Overlap spotted'
            : c === 'chatter'
              ? 'Chat skipped'
              : c === 'filler'
                ? 'Filler skipped'
                : c === 'note'
                  ? 'Saved note'
                  : res.events_emitted.some((e) => e.type === 'RESCHEDULED')
                    ? 'Rescheduled'
                    : `Added ${res.commitments.length}`,
      })
      if (res.assistant_reply) {
        setAssistantReply(res.assistant_reply)
        if (res.assistant_reply.audio_base64) {
          playBase64Audio(res.assistant_reply.audio_base64, res.assistant_reply.audio_format || 'mp3', {
            onBlocked: () => notify('Audio blocked by browser — tap the speaker icon to hear Pakka', 'amber'),
          })
        }
        notify('Answered from your schedule', 'emerald')
      } else if (colEv) {
        setAssistantReply(null)
        if (typeof colEv.audio_base64 === 'string') {
          playBase64Audio(colEv.audio_base64, String(colEv.audio_format || 'wav'))
        }
        notify(String(colEv.spoken_alert || 'Schedule overlap detected!'), 'coral')
      } else {
        setAssistantReply(null)
        notify(
          c === 'chatter'
            ? 'Casual chat ignored — nothing added'
            : c === 'filler'
              ? 'Polite filler filtered out'
              : res.events_emitted.some((e) => e.type === 'RESCHEDULED')
                ? 'Moved to the new time & checked overlaps!'
                : `Added ${res.commitments.length} item${res.commitments.length === 1 ? '' : 's'}`,
          c === 'hard' ? 'emerald' : c === 'soft' ? 'amber' : 'neutral',
        )
      }
      await refreshAll()
    } catch (err) {
      const raw = err instanceof Error ? err.message : ''
      const friendly = /500|502|503|504|failed to fetch|network/i.test(raw)
        ? 'Server is waking up or busy right now — tap Demo to explore instantly, or retry in a moment.'
        : 'Couldn’t process that just now — please try again.'
      notify(friendly, 'amber')
    } finally {
      setBusy(false)
    }
  }

  const handleUploadDoc = async (file: File) => {
    setBusy(true)
    notify(`Reading "${file.name}"…`, 'neutral')
    try {
      await api.ingestDocument(file, selectedLang)
      notify(`Finished scanning ${file.name}`, 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Couldn't read file: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setBusy(false)
    }
  }

  const handleRunReplay = async () => {
    setIsReplaying(true)
    setActiveTab('live')
    try {
      await api.runInstantDemo(true)
      notify('Sample day loaded instantly (0 API calls) — check Today & Calendar!', 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Demo error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setIsReplaying(false)
    }
  }

  const handleRescue = async (utteranceId: string) => {
    try {
      await api.rescueUtterance(utteranceId)
      notify('Moved into Maybe so you can lock it anytime', 'amber')
      await refreshAll()
    } catch (err) {
      notify(`Couldn't recover item: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleConfirm = async (id: string) => {
    await api.confirmCommitment(id)
    notify('Locked in with a ready draft', 'emerald')
    await refreshAll()
  }

  const handleComplete = async (id: string) => {
    await api.completeCommitment(id)
    notify('Nice — marked done!', 'emerald')
    await refreshAll()
  }

  const handleDefer = async (id: string) => {
    const res = await api.deferCommitment(id, 'Kal dekhta hoon, abhi mood nahi hai.')
    if (res.circuit_breaker_triggered) {
      setCircuitTarget(res.commitment)
      notify(
        res.protected_blocked
          ? res.message || 'Important task — delay not allowed!'
          : 'Paused after 2 delays — quick 60s start!',
        'coral',
      )
    } else {
      notify('Moved back once — we’ll nudge you next time', 'amber')
    }
    await refreshAll()
  }

  const handleTranslate = async (id: string, lang: string) => {
    try {
      const res = await api.translateDraft(id, lang)
      if (res.integrity_ok === false && res.warnings?.length) {
        notify(`Check translation: ${res.warnings[0]}`, 'amber')
      } else {
        notify('Draft translated & numbers verified!', 'emerald')
      }
      await refreshAll()
    } catch (err) {
      notify(`Translate error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleSpeakReply = async (question: string) => {
    try {
      const res = await api.askAssistant(question, selectedLang, true)
      setAssistantReply(res)
      if (res.audio_base64) playBase64Audio(res.audio_base64, res.audio_format || 'wav')
    } catch (err) {
      notify(`Voice reply error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleResolveConflict = async (id: string) => {
    setResolvingId(id)
    try {
      const res = await api.resolveConflict(id, selectedLang)
      notify(`Moved to ${res.new_time_label} & drafted reschedule message!`, 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Couldn't resolve overlap: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setResolvingId(null)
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
      notify(`Check failed: ${err instanceof Error ? err.message : 'error'}`, 'coral')
      setBenchmarkOpen(false)
    } finally {
      setBenchmarkLoading(false)
    }
  }

  const handleClearAll = async () => {
    try {
      await api.resetSession()
      setAssistantReply(null)
      setCircuitTarget(null)
      setMorningTriage(null)
      notify('Cleared all events, notes, and logs', 'neutral')
      await refreshAll()
    } catch (err) {
      notify(`Clear failed: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleSetClock = async (payload: { target_iso?: string; offset_minutes?: number }) => {
    try {
      const res = await api.setDevClock(payload)
      setDevClock(res)
      if (res.reminders_fired?.length) {
        const first = res.reminders_fired[0]
        notify(
          `Reminder fired (${first.minutes_until_due}m): ${first.commitment.title}`,
          'amber',
        )
      } else {
        notify('Test clock updated', 'neutral')
      }
      await refreshAll()
    } catch (err) {
      notify(`Clock error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleResetClock = async () => {
    try {
      const res = await api.resetDevClock()
      setDevClock(res)
      notify('Synced back to real IST time', 'emerald')
      await refreshAll()
    } catch (err) {
      notify(`Sync error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleEnableNotifications = async () => {
    const p = await requestNotificationPermission()
    setNotifPerm(p)
    notify(
      p === 'granted' ? 'Desktop reminders enabled!' : 'Notifications blocked in browser settings',
      p === 'granted' ? 'emerald' : 'amber',
    )
  }

  const handleDeleteCommitment = async (c: Commitment) => {
    try {
      const res = await api.deleteCommitment(c.id)
      setUndoDelete(res.snapshot)
      notify(`Deleted "${c.title}"`, 'neutral')
      window.setTimeout(() => setUndoDelete((prev) => (prev?.id === res.snapshot.id ? null : prev)), 7000)
      await refreshAll()
    } catch (err) {
      notify(`Delete failed: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  const handleUndoDelete = async () => {
    if (!undoDelete) return
    const snap = undoDelete
    setUndoDelete(null)
    try {
      await api.createCommitment({
        title: snap.title,
        direction: snap.direction,
        counterparty: snap.counterparty || undefined,
        due_iso: snap.due_iso || null,
        duration_minutes: snap.duration_minutes || 60,
        recurrence_rule: snap.recurrence_rule || null,
        status: snap.status === 'soft_maybe' ? 'soft_maybe' : 'scheduled',
      })
      notify(`Restored "${snap.title}"`, 'emerald')
      await refreshAll()
    } catch {
      notify('Could not undo delete', 'coral')
    }
  }

  const publicPactCode =
    typeof window !== 'undefined' ? new URLSearchParams(window.location.search).get('pact') : null
  if (publicPactCode) {
    return <PublicPactView code={publicPactCode} />
  }

  const allCalendarItems = [...ledger.outbound, ...ledger.inbound, ...ledger.soft_maybe]
  const todayKeyIst = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(nowDate)
  const todayCalendarCount = allCalendarItems.filter((c) => {
    if (!c.due_iso) return false
    const dt = new Date(c.due_iso)
    if (Number.isNaN(dt.getTime())) return false
    return (
      new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Asia/Kolkata',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }).format(dt) === todayKeyIst
    )
  }).length

  const isNightTime = (() => {
    const parts = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Kolkata',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(nowDate)
    const hh = parseInt(parts.find((p) => p.type === 'hour')?.value || '12', 10)
    const mm = parseInt(parts.find((p) => p.type === 'minute')?.value || '0', 10)
    const mins = (hh % 24) * 60 + mm
    return mins >= 20 * 60 + 30 || mins < 5 * 60
  })()

  const latestUtt = ledger.recent_utterances[0]
  const mochiMood: MochiMood = circuitTarget
    ? 'nodelay'
    : micState === 'MUTED'
      ? 'muted'
      : isAudioPlaying() || Boolean(assistantReply)
        ? 'talk'
        : micState === 'SPEECH_ACTIVE' || micState === 'LISTENING_SILENCE' || busy
          ? 'listen'
          : toast?.tone === 'coral'
            ? 'nodelay'
            : toast?.tone === 'emerald'
              ? 'proof'
              : isNightTime
                ? 'debrief'
                : ledger.collision_count > 0
                  ? 'clash'
                  : latestUtt?.classification === 'filler'
                    ? 'filler'
                    : 'idle'

  const mochiMessage = toast?.text
    ? toast.text
    : circuitTarget
      ? `Kripya "${circuitTarget.title}" ko delay mat kijiye — bas 5 minute se shuru karte hain.`
      : assistantReply
        ? assistantReply.answer
        : micState === 'SPEECH_ACTIVE'
          ? 'Listening closely… go ahead in Hinglish, Hindi, or any Indian language.'
          : micState === 'LISTENING_SILENCE'
            ? 'Quietly armed — small talk stays out, real promises lock in.'
            : isNightTime
              ? 'Evening time! Ready for your 9 PM Debrief & Excuses Mirror in Insights.'
              : ledger.collision_count > 0
                ? `Whoa — ${ledger.collision_count} overlapping promise${ledger.collision_count > 1 ? 's' : ''} on your calendar. Tap to check!`
                : latestUtt?.classification === 'filler'
                  ? 'Just tossed polite filler off your calendar!'
                  : undefined

  const appBgByMood: Record<MochiMood, string> = {
    idle: 'bg-[#FAF9F6]',
    listen: 'bg-[#F3FBF7]',
    talk: 'bg-[#F3F9FD]',
    filler: 'bg-[#F6F6F5]',
    clash: 'bg-[#FCF9EF]',
    nodelay: 'bg-[#FDF4F5]',
    proof: 'bg-[#F3FBF7]',
    debrief: 'bg-[#F4F5FC]',
    muted: 'bg-[#F6F5F3]',
  }

  return (
    <div className={`min-h-screen ${appBgByMood[mochiMood]} text-[#18181B] transition-colors duration-700`}>
      <TopControlBar
        activeTab={activeTab}
        onSelectTab={(t) => {
          setActiveTab(t)
          if (t === 'stack') refreshAll(true)
        }}
        scheduledCount={todayCalendarCount}
        collisionCount={ledger.collision_count}
        languages={languages}
        selectedLang={selectedLang}
        onSelectLang={setSelectedLang}
        onRunReplay={handleRunReplay}
        isReplaying={isReplaying}
        wsConnected={wsConnected}
        onClearAll={handleClearAll}
        onOpenGuide={() => setShowHowToUse(true)}
        notifPermission={notifPerm}
        onEnableNotifications={handleEnableNotifications}
        devClock={devClock}
        nowDate={nowDate}
        onSetClock={handleSetClock}
        onResetClock={handleResetClock}
      />

      {/* Floating Pill Toast (on Today tab Mochi's speech bubble already shows status — only float for Undo or other tabs) */}
      {((toast && activeTab !== 'live') || undoDelete) && (
        <div className="fixed left-1/2 top-16 z-40 flex max-w-[92vw] -translate-x-1/2 items-center gap-2 px-2">
          {toast && (activeTab !== 'live' || undoDelete) && (
            <div
              className={`pointer-events-none animate-slide-up truncate rounded-full border px-4 py-2 text-xs font-semibold shadow-lifted backdrop-blur-md ${
                toast.tone === 'emerald'
                  ? 'border-emerald-200 bg-emerald-600 text-white'
                  : toast.tone === 'amber'
                    ? 'border-amber-200 bg-amber-500 text-white'
                    : toast.tone === 'coral'
                      ? 'border-rose-200 bg-rose-600 text-white'
                      : 'border-[#EAE7E1] bg-[#18181B] text-white'
              }`}
            >
              {toast.text}
            </div>
          )}
          {undoDelete && (
            <button
              type="button"
              onClick={handleUndoDelete}
              className="shrink-0 animate-slide-up rounded-full bg-white px-3.5 py-2 text-xs font-bold text-emerald-700 shadow-lifted ring-1 ring-emerald-200 hover:bg-emerald-50"
            >
              Undo
            </button>
          )}
        </div>
      )}

      {/* Spacious Responsive Content (2-column workspace on desktop, single-column on mobile) */}
      <main className="mx-auto max-w-6xl px-4 pb-28 pt-5 sm:px-6 md:pb-12">
        {backendStatus === 'waking' && (
          <div className="mb-4 flex items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50/90 px-4 py-2.5 text-xs text-amber-950">
            <span>
              <span className="mr-1.5 inline-block h-2 w-2 animate-pulse rounded-full bg-amber-500" />
              {previewActive
                ? 'Viewing instant offline preview — waking up free server in the background…'
                : 'Waking up free server (usually ~20s)… tap Preview to explore instantly.'}
            </span>
            {!previewActive && (
              <button
                type="button"
                onClick={handleLoadOfflinePreview}
                className="shrink-0 rounded-full bg-amber-500 px-3 py-1 text-[11px] font-semibold text-white hover:bg-amber-600"
              >
                Preview
              </button>
            )}
          </div>
        )}
        {activeTab === 'live' && (
          <div className="space-y-5 lg:grid lg:grid-cols-12 lg:items-start lg:gap-6 lg:space-y-0">
            <div className="lg:sticky lg:top-20 lg:col-span-5">
              <AmbientCapture
                micState={micState}
                onToggleMic={handleToggleMic}
                onToggleMute={toggleMute}
                audioPurgedCount={ledger.audio_purged_count}
                onSendText={handleSendText}
                onUploadDoc={handleUploadDoc}
                busy={busy}
                sttMode={sttMode}
                onToggleSttMode={() =>
                  setSttMode((m) => (m === 'auto' ? 'dictate' : m === 'dictate' ? 'saaras' : 'auto'))
                }
                assistantReply={assistantReply}
                lastTranscript={lastTranscript}
                onDismissTranscript={() => setLastTranscript(null)}
                onDismissReply={() => setAssistantReply(null)}
                onSpeakReply={handleSpeakReply}
                onContactSaved={async (name, phone) => {
                  await api.saveContact({ name, phone })
                  notify(`Saved ${name} (${phone}) — tap Call anytime!`, 'emerald')
                  if (assistantReply?.question) {
                    const re = await api.ingestText(assistantReply.question, selectedLang)
                    if (re.assistant_reply) setAssistantReply(re.assistant_reply)
                  }
                  refreshAll()
                }}
                mochiMood={mochiMood}
                mochiMessage={mochiMessage}
                collisionCount={ledger.collision_count}
                pendingCount={ledger.outbound.length + ledger.inbound.length}
                completedCount={ledger.completed.length}
                notesCount={notes.length}
                triageCount={morningTriage?.needs_triage ? morningTriage.today_count : 0}
                onOpenTriage={() => setTriageOpen(true)}
                onOpenCalendar={() => setActiveTab('calendar')}
              />
            </div>

            <div className="space-y-5 lg:col-span-7">
              <PromiseLedger
                outbound={ledger.outbound}
                inbound={ledger.inbound}
                softMaybe={ledger.soft_maybe}
                completed={ledger.completed}
                languages={languages}
                selectedLang={selectedLang}
                onConfirm={handleConfirm}
                onComplete={handleComplete}
                onDefer={handleDefer}
                onTranslate={handleTranslate}
                onOpenCircuitBreaker={(c) => setCircuitTarget(c)}
                onVerify={handleVerify}
                onStartFocus={(c) => setFocusTarget(c)}
                onSharePact={(c) => setPactTarget(c)}
                onDelete={handleDeleteCommitment}
                onRefresh={() => refreshAll()}
                onNotify={notify}
                nowDate={nowDate}
              />

              <SavedNotes
                notes={notes}
                onDelete={async (id) => {
                  await api.deleteNote(id)
                  refreshAll()
                }}
              />

              <PrismStream utterances={ledger.recent_utterances} onRescue={handleRescue} />
            </div>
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
            onResolveConflict={handleResolveConflict}
            resolvingId={resolvingId}
            nowDate={nowDate}
            onStartFocus={(c) => setFocusTarget(c)}
            onRefresh={() => refreshAll()}
            onDelete={handleDeleteCommitment}
            onNotify={notify}
          />
        )}

        {activeTab === 'stack' && (
          <div className="space-y-4">
            <div className="inline-flex w-full items-center gap-1 rounded-full border border-[#EAE7E1] bg-white p-1 shadow-sm sm:w-auto">
              {(
                [
                  { key: 'habits', label: 'Habits' },
                  { key: 'tools', label: 'Tools & Sync' },
                  { key: 'voice', label: 'Voice & AI' },
                ] as const
              ).map((t) => {
                const active = insightsTab === t.key
                return (
                  <button
                    key={t.key}
                    type="button"
                    onClick={() => setInsightsTab(t.key)}
                    className={`flex-1 rounded-full px-4 py-1.5 text-xs font-semibold transition sm:flex-none ${
                      active
                        ? 'bg-[#18181B] text-white shadow-sm'
                        : 'text-[#71717A] hover:bg-[#FAF9F6] hover:text-[#18181B]'
                    }`}
                  >
                    {t.label}
                  </button>
                )
              })}
            </div>

            {(insightsTab === 'habits' || insightsTab === 'tools') && (
              <HabitInsightsPanel refreshSignal={insightsTick} onNotify={notify} section={insightsTab} />
            )}
            {(insightsTab === 'tools' || insightsTab === 'voice') && (
              <SarvamStackView
                telemetry={telemetry}
                languages={languages}
                defaultLang={selectedLang}
                onRefresh={() => refreshAll(true)}
                section={insightsTab}
              />
            )}
          </div>
        )}
      </main>

      {triageOpen && morningTriage && (
        <MorningTriageModal
          triage={morningTriage}
          onClose={() => setTriageOpen(false)}
          onApplied={(msg) => {
            notify(msg, 'emerald')
            refreshAll()
          }}
        />
      )}

      {circuitTarget && (
        <CircuitBreakerModal
          commitment={circuitTarget}
          languageCode={selectedLang}
          onClose={() => setCircuitTarget(null)}
          onUpdated={() => refreshAll()}
        />
      )}

      {focusTarget && (
        <FocusRoomModal
          commitment={focusTarget}
          languageCode={selectedLang}
          onClose={() => setFocusTarget(null)}
          onCompleted={(c) => {
            notify(`Awesome win — completed "${c.title}"!`, 'emerald')
            refreshAll()
          }}
          onUpdated={() => refreshAll()}
          onNotify={notify}
        />
      )}

      {pactTarget && (
        <PactModal
          commitment={pactTarget}
          onClose={() => setPactTarget(null)}
          onNotify={notify}
        />
      )}

      {benchmarkOpen && (
        <BenchmarkModal
          result={benchmarkResult}
          loading={benchmarkLoading}
          onClose={() => setBenchmarkOpen(false)}
        />
      )}

      {showHowToUse && (
        <HowToUseModal
          onClose={dismissHowToUse}
          onLoadDemo={handleRunReplay}
          onTrySampleText={(txt) => {
            setActiveTab('live')
            handleSendText(txt)
          }}
          isReplaying={isReplaying}
        />
      )}
    </div>
  )
}
