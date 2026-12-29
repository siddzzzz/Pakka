import { CheckCircle2, ChevronDown, Gauge, Loader2, Mail, Mic, Play, RefreshCw, Shield, Square, Trash2, Volume2, Wrench } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, getSessionId, rotateSessionId } from '../api'
import type {
  CoworkRunResult,
  DebriefResponse,
  EmailScanResult,
  EmailStatus,
  LanguageInfo,
  RaceResult,
  TelemetrySummary,
} from '../types'
import { encodeWavFromChunks, playBase64Audio, stopActiveAudio } from '../utils/audio'

const RACE_SAMPLES = [
  'Haan yaar pakka, kabhi milte hain jaldi.',
  'Aaj shaam 6 baje tak Rohan ko pitch deck bhej dunga.',
  'Shayad weekend pe gym jaane ka try karunga.',
  'Done boss, dekhte hain kya hota hai.',
]

interface Props {
  telemetry: TelemetrySummary | null
  languages: LanguageInfo[]
  defaultLang: string
  onRefresh: () => void
  section?: 'tools' | 'voice' | 'all'
}

export function SarvamStackView({ telemetry, languages, defaultLang, onRefresh, section = 'all' }: Props) {
  const showTools = section === 'all' || section === 'tools'
  const showVoice = section === 'all' || section === 'voice'
  const [lang, setLang] = useState(defaultLang)
  const [useClone, setUseClone] = useState(false)
  const [loading, setLoading] = useState(false)
  const [debrief, setDebrief] = useState<DebriefResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [showTech, setShowTech] = useState(true)

  // Content Studio 10s voice-clone & Bulbul voice selector state
  const [voiceReady, setVoiceReady] = useState(false)
  const [voiceId, setVoiceId] = useState<string | null>(null)
  const [selectedVoice, setSelectedVoice] = useState<string>(() => {
    try {
      return window.localStorage.getItem('pakka_bulbul_voice') || 'shubh'
    } catch {
      return 'shubh'
    }
  })
  const [voiceOptions, setVoiceOptions] = useState<Array<{ id: string; label: string; style: string }>>([
    { id: 'shubh', label: 'Shubh', style: 'Warm · Default' },
    { id: 'priya', label: 'Priya', style: 'Clear · Friendly' },
    { id: 'rahul', label: 'Rahul', style: 'Calm · Steady' },
    { id: 'neha', label: 'Neha', style: 'Bright · Energetic' },
  ])
  const [previewingVoice, setPreviewingVoice] = useState(false)
  const voiceCacheRef = useRef<Record<string, { b64: string; fmt: string }>>({})
  const [recording, setRecording] = useState(false)
  const [recordSecs, setRecordSecs] = useState(0)
  const [cloning, setCloning] = useState(false)
  const [cloneMsg, setCloneMsg] = useState<string | null>(null)
  const [cloneErr, setCloneErr] = useState<string | null>(null)

  // Gmail / Sample Inbox auto-schedule state
  const [emailStatus, setEmailStatus] = useState<EmailStatus | null>(null)
  const [scanningEmail, setScanningEmail] = useState(false)
  const [scanResult, setScanResult] = useState<EmailScanResult | null>(null)
  const [scanErr, setScanErr] = useState<string | null>(null)

  // Prism vs Token Factory Speed Race state
  const [raceInput, setRaceInput] = useState(RACE_SAMPLES[0])
  const [racing, setRacing] = useState(false)
  const [raceResult, setRaceResult] = useState<RaceResult | null>(null)
  const [raceErr, setRaceErr] = useState<string | null>(null)

  // Cowork Managed Agent smoke test state
  const [coworkTesting, setCoworkTesting] = useState(false)
  const [coworkResult, setCoworkResult] = useState<CoworkRunResult | null>(null)
  const [coworkErr, setCoworkErr] = useState<string | null>(null)

  // Private browser session state
  const [sessionId, setSessionId] = useState(() => getSessionId())
  const [sessionBusy, setSessionBusy] = useState(false)
  const [sessionMsg, setSessionMsg] = useState<string | null>(null)
  const [usage, setUsage] = useState<{ daily_used: number; daily_limit: number; per_min_limit: number } | null>(null)

  const streamRef = useRef<MediaStream | null>(null)
  const ctxRef = useRef<AudioContext | null>(null)
  const procRef = useRef<ScriptProcessorNode | null>(null)
  const chunksRef = useRef<Float32Array[]>([])
  const timerRef = useRef<number | null>(null)
  const startTimeRef = useRef<number>(0)

  useEffect(() => {
    api
      .voiceCloneStatus()
      .then((res) => {
        setVoiceReady(res.configured)
        setVoiceId(res.voice_id)
        if (res.configured) setUseClone(true)
      })
      .catch(() => {})
    api
      .getVoicePreference()
      .then((res) => {
        if (res.voices?.length) setVoiceOptions(res.voices)
        const saved = (() => {
          try {
            return window.localStorage.getItem('pakka_bulbul_voice')
          } catch {
            return null
          }
        })()
        if (saved && saved !== res.speaker) {
          api.setVoicePreference(saved).catch(() => {})
          setSelectedVoice(saved)
        } else if (res.speaker) {
          setSelectedVoice(res.speaker)
        }
      })
      .catch(() => {})
    api
      .emailStatus()
      .then((res) => setEmailStatus(res))
      .catch(() => {})
    api
      .usage()
      .then((res) => setUsage(res))
      .catch(() => {})
  }, [])

  async function handleScanInbox(useSample: boolean) {
    setScanningEmail(true)
    setScanErr(null)
    try {
      const res = await api.scanEmails(useSample, lang)
      setScanResult(res)
      onRefresh()
    } catch (err) {
      setScanErr(err instanceof Error ? err.message : 'Email scan failed')
    } finally {
      setScanningEmail(false)
    }
  }

  async function handleRaceModels() {
    if (!raceInput.trim()) return
    setRacing(true)
    setRaceErr(null)
    try {
      const res = await api.raceModels(raceInput.trim())
      setRaceResult(res)
      onRefresh()
    } catch (err) {
      setRaceErr(err instanceof Error ? err.message : 'Speed race failed')
    } finally {
      setRacing(false)
    }
  }

  async function handleTestCowork() {
    setCoworkTesting(true)
    setCoworkErr(null)
    try {
      const res = await api.runCoworkAgent(
        'Commitment: Pay BESCOM electricity bill Rs 2450 by tomorrow 6 PM IST. Build a ready-to-send note, safe UPI intent if helpful, and 3-step micro-checklist.',
        'BESCOM electricity bill',
      )
      setCoworkResult(res)
      onRefresh()
    } catch (err) {
      setCoworkErr(err instanceof Error ? err.message : 'Cowork agent test failed')
    } finally {
      setCoworkTesting(false)
    }
  }

  const stopRecording = async (shouldUpload: boolean) => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current)
      timerRef.current = null
    }
    const sampleRate = ctxRef.current?.sampleRate || 16000
    procRef.current?.disconnect()
    procRef.current = null
    ctxRef.current?.close().catch(() => {})
    ctxRef.current = null
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    setRecording(false)

    const chunks = chunksRef.current
    chunksRef.current = []
    if (!shouldUpload || chunks.length === 0) return

    setCloning(true)
    setCloneErr(null)
    setCloneMsg(null)
    try {
      const wavBlob = encodeWavFromChunks(chunks, sampleRate, 16000)
      const res = await api.registerVoiceClone(wavBlob, 'Pakka Future-You', lang)
      setVoiceReady(true)
      setVoiceId(res.voice_id)
      setUseClone(true)
      setCloneMsg('Your voice is ready! Future nudges & debriefs can speak in your own voice.')
      onRefresh()
    } catch (err) {
      setCloneErr(err instanceof Error ? err.message : 'Could not clone voice')
    } finally {
      setCloning(false)
    }
  }

  useEffect(() => {
    return () => {
      stopRecording(false)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  async function startRecording() {
    setCloneErr(null)
    setCloneMsg(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      streamRef.current = stream
      const ctx = new AudioContext()
      ctxRef.current = ctx
      const src = ctx.createMediaStreamSource(stream)
      const proc = ctx.createScriptProcessor(4096, 1, 1)
      procRef.current = proc
      chunksRef.current = []

      proc.onaudioprocess = (ev) => {
        const input = ev.inputBuffer.getChannelData(0)
        const copy = new Float32Array(input.length)
        copy.set(input)
        chunksRef.current.push(copy)
      }

      src.connect(proc)
      proc.connect(ctx.destination)
      setRecording(true)
      setRecordSecs(0)
      startTimeRef.current = Date.now()

      timerRef.current = window.setInterval(() => {
        const elapsed = Math.floor((Date.now() - startTimeRef.current) / 1000)
        setRecordSecs(elapsed)
        if (elapsed >= 10) {
          stopRecording(true)
        }
      }, 250)
    } catch (err) {
      setCloneErr(err instanceof Error ? err.message : 'Microphone access denied')
    }
  }

  async function handleGenerateDebrief() {
    setLoading(true)
    setError(null)
    try {
      const res = await api.generateDebrief(lang, useClone)
      setDebrief(res)
      if (res.audio_base64) playBase64Audio(res.audio_base64, res.audio_format || 'wav')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not generate debrief')
    } finally {
      setLoading(false)
    }
  }

  async function handleClearSession() {
    setSessionBusy(true)
    setSessionMsg(null)
    try {
      await api.resetSession()
      setSessionMsg('Cleared your browser session. Other visitors are unaffected.')
      onRefresh()
    } catch (err) {
      setSessionMsg(err instanceof Error ? err.message : 'Could not clear session')
    } finally {
      setSessionBusy(false)
    }
  }

  function handleNewSession() {
    const next = rotateSessionId()
    setSessionId(next)
    setSessionMsg('Switched to a fresh isolated session — reloading…')
    window.setTimeout(() => window.location.reload(), 400)
  }

  return (
    <div className="space-y-5">
      {/* Card 1: Nightly Spoken Debrief & Card 2: Future-You Voice Clone */}
      {showVoice && (
      <>
      <section className="animate-slide-up rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
              <Volume2 className="h-3.5 w-3.5" /> Spoken Summary
            </div>
            <h2 className="mt-2 text-lg font-bold tracking-tight text-[#18181B]">9 PM Daily Debrief</h2>
            <p className="mt-0.5 text-xs text-[#71717A]">
              Listen to a warm 30-second recap of what you locked, who owes you, and what got filtered out.
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          <select
            value={lang}
            onChange={(e) => setLang(e.target.value)}
            className="rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs font-medium text-[#18181B] outline-none"
          >
            {languages.map((l) => (
              <option key={l.code} value={l.code}>
                {l.native} ({l.name})
              </option>
            ))}
          </select>

          <select
            value={selectedVoice}
            onChange={async (e) => {
              const next = e.target.value
              setSelectedVoice(next)
              try {
                window.localStorage.setItem('pakka_bulbul_voice', next)
              } catch {
                // ignore
              }
              await api.setVoicePreference(next).catch(() => {})
            }}
            className="rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs font-medium text-[#18181B] outline-none"
            aria-label="Mochi voice"
            title="Choose Mochi's Bulbul v3 speaking voice"
          >
            {voiceOptions.map((v) => (
              <option key={v.id} value={v.id}>
                Voice: {v.label} ({v.style})
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={previewingVoice}
            onClick={async () => {
              const key = `${selectedVoice}:${lang}`
              const hit = voiceCacheRef.current[key]
              if (hit) {
                playBase64Audio(hit.b64, hit.fmt)
                return
              }
              setPreviewingVoice(true)
              setError(null)
              try {
                const res = await api.previewVoice(selectedVoice, lang)
                if (res.audio_base64) {
                  voiceCacheRef.current[key] = { b64: res.audio_base64, fmt: res.audio_format || 'mp3' }
                  playBase64Audio(res.audio_base64, res.audio_format || 'mp3')
                } else {
                  setError('Preview unavailable right now — check API key or try again.')
                }
              } catch (err) {
                setError(err instanceof Error ? err.message : 'Preview unavailable')
              } finally {
                setPreviewingVoice(false)
              }
            }}
            className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-2 text-xs font-semibold text-[#18181B] transition hover:bg-[#FAF9F6] active:scale-95 disabled:opacity-50"
            title="Hear a quick sample of the selected Bulbul v3 voice"
          >
            {previewingVoice ? <Loader2 className="h-3 w-3 animate-spin" /> : <Volume2 className="h-3 w-3" />}
            Preview
          </button>

          <label className="flex cursor-pointer items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs font-medium text-[#52525B]">
            <input
              type="checkbox"
              checked={useClone}
              onChange={(e) => setUseClone(e.target.checked)}
              className="accent-[#18181B]"
            />
            My cloned voice
          </label>

          <button
            onClick={handleGenerateDebrief}
            disabled={loading}
            className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50"
          >
            {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
            {loading ? 'Preparing…' : 'Play Recap'}
          </button>
        </div>

        {error && <div className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">{error}</div>}

        {debrief && (
          <div className="mt-4 space-y-3 border-t border-[#F0EDE8] pt-4">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {[
                { label: 'Locked', value: debrief.stats.locked, cls: 'text-emerald-600' },
                { label: 'Owed to you', value: debrief.stats.inbound, cls: 'text-[#18181B]' },
                { label: 'Filtered', value: debrief.stats.fillers_blocked, cls: 'text-[#71717A]' },
                {
                  label: 'Conflicts',
                  value: debrief.stats.collisions,
                  cls: debrief.stats.collisions > 0 ? 'text-rose-600' : 'text-[#71717A]',
                },
              ].map((s) => (
                <div key={s.label} className="rounded-2xl bg-[#FAF9F6] p-3 text-center">
                  <div className={`text-2xl font-bold tabular-nums ${s.cls}`}>{s.value}</div>
                  <div className="mt-0.5 text-[10px] font-medium text-[#71717A]">{s.label}</div>
                </div>
              ))}
            </div>

            {debrief.audio_base64 && (
              <audio
                controls
                onPlay={stopActiveAudio}
                className="w-full"
                src={`data:${debrief.audio_format === 'mp3' ? 'audio/mpeg' : 'audio/wav'};base64,${debrief.audio_base64}`}
              />
            )}

            <p className="whitespace-pre-wrap rounded-2xl bg-[#FAF9F6] p-3.5 text-xs leading-relaxed text-[#27272A]">
              {debrief.summary_markdown}
            </p>
          </div>
        )}
      </section>

      {/* Card 2: Future-You Voice Clone (Content Studio) */}
      <section className="animate-slide-up rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold tracking-tight text-[#18181B]">Future-You Voice Clone</h2>
              {voiceReady && (
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                  <CheckCircle2 className="h-3 w-3" /> Voice ready
                </span>
              )}
            </div>
            <p className="mt-0.5 text-xs text-[#71717A]">
              Record a 10-second sample via Sarvam Content Studio so reminders can call you out in your own voice.
              Sample stays strictly in RAM and is wiped right after cloning.
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          {!recording ? (
            <button
              onClick={startRecording}
              disabled={cloning}
              className="inline-flex items-center gap-2 rounded-full bg-[#18181B] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50"
            >
              {cloning ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Mic className="h-3.5 w-3.5" />}
              {cloning ? 'Cloning voice…' : voiceReady ? 'Re-record 10s Sample' : 'Record 10s Sample'}
            </button>
          ) : (
            <button
              onClick={() => stopRecording(recordSecs >= 5)}
              className="inline-flex items-center gap-2 rounded-full bg-rose-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-rose-700 active:scale-95"
            >
              <Square className="h-3 w-3 fill-current" />
              <span className="tabular-nums">
                {recordSecs < 10 ? `00:${String(10 - recordSecs).padStart(2, '0')} left` : 'Finishing…'}
              </span>
              {recordSecs >= 5 && <span className="opacity-80">· Stop</span>}
            </button>
          )}

          {voiceId && (
            <span className="font-mono text-[10px] text-[#A1A1AA]">ID: {voiceId.slice(0, 18)}…</span>
          )}
        </div>

        {cloneMsg && <div className="mt-3 rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-800">{cloneMsg}</div>}
        {cloneErr && <div className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">{cloneErr}</div>}
      </section>
      </>
      )}

      {/* Card 3: Inbox Auto-Schedule (Read-only Gmail IMAP or Sample Inbox) */}
      {showTools && (
      <section className="animate-slide-up rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <div className="inline-flex items-center gap-1.5 rounded-full bg-zinc-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#18181B]">
                <Mail className="h-3.5 w-3.5" /> Inbox Auto-Schedule
              </div>
              {emailStatus?.configured && (
                <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                  Gmail connected ({emailStatus.user_hint})
                </span>
              )}
            </div>
            <h2 className="mt-2 text-base font-bold tracking-tight text-[#18181B]">Scan Emails for Deadlines</h2>
            <p className="mt-0.5 text-xs text-[#71717A]">
              Read-only scan ignores promo newsletters and auto-schedules real bills &amp; deadlines straight onto your
              calendar. Add <code className="rounded bg-[#FAF9F6] px-1">GMAIL_IMAP_USER</code> &amp;{' '}
              <code className="rounded bg-[#FAF9F6] px-1">GMAIL_IMAP_APP_PASSWORD</code> in <code>.env</code> for
              your live Gmail.
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-2">
          {emailStatus?.configured && (
            <button
              onClick={() => handleScanInbox(false)}
              disabled={scanningEmail}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-zinc-800 disabled:opacity-50"
            >
              {scanningEmail ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Mail className="h-3.5 w-3.5" />}
              Scan Live Gmail
            </button>
          )}
          <button
            onClick={() => handleScanInbox(true)}
            disabled={scanningEmail}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-2 text-xs font-semibold transition active:scale-95 disabled:opacity-50 ${
              emailStatus?.configured
                ? 'border border-[#EAE7E1] bg-white text-[#18181B] hover:bg-[#FAF9F6]'
                : 'bg-[#18181B] text-white shadow-sm hover:bg-zinc-800'
            }`}
          >
            {scanningEmail ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Mail className="h-3.5 w-3.5" />}
            {scanningEmail ? 'Scanning…' : 'Scan Sample Inbox'}
          </button>
        </div>

        {scanErr && <div className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">{scanErr}</div>}

        {scanResult && (
          <div className="mt-4 space-y-2 border-t border-[#F0EDE8] pt-3">
            <div className="text-xs font-semibold text-[#18181B]">
              Scanned {scanResult.emails_scanned} emails ·{' '}
              <span className="text-emerald-700">{scanResult.scheduled_count} scheduled</span> ·{' '}
              <span className="text-[#71717A]">{scanResult.ignored_count} ignored</span>
            </div>
            <div className="space-y-1.5">
              {scanResult.items.map((it, i) => (
                <div
                  key={i}
                  className="flex items-center justify-between gap-2 rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs"
                >
                  <div className="min-w-0">
                    <div className="truncate font-semibold text-[#18181B]">{it.subject}</div>
                    {it.commitments.length > 0 && (
                      <div className="truncate text-[11px] text-emerald-700">→ {it.commitments.join(', ')}</div>
                    )}
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      it.outcome === 'scheduled' ? 'bg-emerald-100 text-emerald-700' : 'bg-zinc-200 text-zinc-600'
                    }`}
                  >
                    {it.outcome === 'scheduled' ? 'Scheduled' : 'Ignored'}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
      )}

      {/* Card 4: Speed Race, Card 5: Under the Hood, Card 6: Isolated Session */}
      {showVoice && (
      <>
      <section className="animate-slide-up rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-zinc-100 px-2.5 py-0.5 text-[11px] font-semibold text-[#18181B]">
              <Gauge className="h-3.5 w-3.5" /> Live Benchmark
            </div>
            <h2 className="mt-2 text-base font-bold tracking-tight text-[#18181B]">
              Prism vs. Token Factory Speed Race
            </h2>
            <p className="mt-0.5 text-xs text-[#71717A]">
              Race Sarvam Prism (Decisions API) against open-weight LLMs on Token Factory on any Hinglish line.
            </p>
          </div>
          {raceResult && (
            <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-bold text-emerald-700">
              {raceResult.speedup_multiplier > 1.05
                ? `${raceResult.speedup_multiplier}× faster (Prism)`
                : 'Latency parity'}
            </span>
          )}
        </div>

        <div className="mt-3 flex flex-wrap gap-1.5">
          {RACE_SAMPLES.map((sample) => (
            <button
              key={sample}
              type="button"
              onClick={() => setRaceInput(sample)}
              className={`rounded-full border px-2.5 py-1 text-[11px] transition ${
                raceInput === sample
                  ? 'border-[#18181B] bg-[#18181B] font-semibold text-white'
                  : 'border-[#EAE7E1] bg-[#FAF9F6] text-[#52525B] hover:border-zinc-300'
              }`}
            >
              {sample.length > 34 ? `${sample.slice(0, 34)}…` : sample}
            </button>
          ))}
        </div>

        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input
            value={raceInput}
            onChange={(e) => setRaceInput(e.target.value)}
            placeholder="Type any Hinglish sentence to race…"
            className="flex-1 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-4 py-2 text-xs text-[#18181B] outline-none focus:border-[#18181B]"
          />
          <button
            onClick={handleRaceModels}
            disabled={racing || !raceInput.trim()}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-full bg-[#18181B] px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50"
          >
            {racing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Gauge className="h-3.5 w-3.5" />}
            {racing ? 'Racing…' : 'Race Models'}
          </button>
        </div>

        {raceErr && <div className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">{raceErr}</div>}

        {raceResult && (() => {
          const allRows = [raceResult.prism, ...raceResult.token_factory_models]
          const maxMs = Math.max(100, ...allRows.map((r) => r.latency_ms || 0))
          return (
            <div className="mt-4 space-y-2.5 border-t border-[#F0EDE8] pt-3">
              {allRows.map((row, idx) => {
                const isPrism = idx === 0
                const pct = Math.max(6, Math.round(((row.latency_ms || 0) / maxMs) * 100))
                return (
                  <div key={`${row.model}-${idx}`} className="space-y-1">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <div className="flex min-w-0 items-center gap-2">
                        <span className="truncate font-semibold text-[#18181B]">{row.model}</span>
                        <span
                          className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            row.classification === 'hard'
                              ? 'bg-emerald-50 text-emerald-700'
                              : row.classification === 'soft'
                                ? 'bg-amber-50 text-amber-700'
                                : row.classification === 'filler'
                                  ? 'bg-zinc-100 text-zinc-600'
                                  : 'bg-rose-50 text-rose-700'
                          }`}
                        >
                          {row.classification}
                        </span>
                      </div>
                      <span className="shrink-0 font-mono text-[11px] font-semibold tabular-nums text-[#52525B]">
                        {row.latency_ms}ms
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-[#F0EDE8]">
                      <div
                        className={`h-full rounded-full transition-all duration-500 ${
                          isPrism ? 'bg-emerald-500' : row.status === 'ok' ? 'bg-zinc-500' : 'bg-rose-300'
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  </div>
                )
              })}
              <p className="pt-1 text-[11px] text-[#71717A]">{raceResult.agreement}</p>
            </div>
          )
        })()}
      </section>

      {/* Card 5: Under the Hood (Sarvam AI Stack) */}
      <section className="overflow-hidden rounded-3xl border border-[#EAE7E1] bg-white shadow-soft">
        <div className="flex items-center justify-between gap-3 px-5 py-4">
          <button onClick={() => setShowTech((v) => !v)} className="flex flex-1 items-center justify-between text-left">
            <div>
              <h2 className="text-sm font-bold text-[#18181B]">Under the Hood · Sarvam AI</h2>
              <p className="text-xs text-[#71717A]">
                {telemetry
                  ? telemetry.total_calls === 0
                    ? `${telemetry.total_products} Sarvam AI products integrated · ready for live calls`
                    : `${telemetry.active_products} of ${telemetry.total_products} products active this session · ${telemetry.total_calls} live calls`
                  : 'Loading live stats…'}
              </p>
            </div>
            <ChevronDown
              className={`mr-2 h-4 w-4 text-[#A1A1AA] transition-transform duration-200 ${showTech ? 'rotate-180' : ''}`}
            />
          </button>
          <button
            onClick={handleTestCowork}
            disabled={coworkTesting}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1.5 text-[11px] font-semibold text-[#18181B] transition hover:border-zinc-300 active:scale-95 disabled:opacity-50"
            title="Run Pakka's Sarvam Cowork Managed Agent live"
          >
            {coworkTesting ? <Loader2 className="h-3 w-3 animate-spin" /> : <Wrench className="h-3 w-3" />}
            {coworkTesting ? 'Running…' : 'Test Cowork Agent'}
          </button>
          <button
            onClick={onRefresh}
            className="flex h-8 w-8 items-center justify-center rounded-full border border-[#EAE7E1] text-[#71717A] transition hover:text-[#18181B] active:scale-90"
            title="Refresh stats"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>

        {coworkErr && <div className="mx-5 mb-3 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">{coworkErr}</div>}
        {coworkResult && (
          <div className="mx-5 mb-4 space-y-1.5 rounded-2xl border border-emerald-200 bg-emerald-50/50 p-3 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-semibold text-emerald-900">
                {coworkResult.agent_name} · {coworkResult.engine}
              </span>
              <span className="font-mono text-[10px] text-emerald-700">{coworkResult.latency_ms}ms</span>
            </div>
            <p className="whitespace-pre-wrap text-[11px] leading-relaxed text-[#27272A]">{coworkResult.output}</p>
            <div className="text-[10px] text-[#71717A]">
              Tools: {coworkResult.tools.join(', ')}
            </div>
          </div>
        )}

        {showTech && telemetry && (
          <div className="space-y-3 border-t border-[#F0EDE8] bg-[#FAF9F6]/60 p-4">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              {telemetry.products.map((p) => {
                const live = p.calls > 0
                return (
                  <div
                    key={p.id}
                    className={`rounded-2xl border p-3 ${
                      live ? 'border-emerald-200 bg-white' : 'border-[#EAE7E1] bg-white/70'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`h-2 w-2 rounded-full ${
                            p.last_status === 'ok'
                              ? 'bg-emerald-500'
                              : p.last_status === 'degraded' || p.last_status === 'fallback'
                                ? 'bg-amber-400'
                                : p.last_status === 'error'
                                  ? 'bg-rose-500'
                                  : 'bg-zinc-300'
                          }`}
                        />
                        <span className="text-xs font-bold text-[#18181B]">{p.name}</span>
                      </div>
                      <span
                        className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-medium tabular-nums ${
                          live ? 'bg-emerald-50 text-emerald-700' : 'bg-zinc-100 text-zinc-500'
                        }`}
                      >
                        {live ? `${p.calls}× · ${p.avg_latency_ms}ms` : 'Ready'}
                      </span>
                    </div>
                    <p className="mt-1.5 text-[11px] leading-relaxed text-[#71717A]">{p.role}</p>
                  </div>
                )
              })}
            </div>
          </div>
        )}
      </section>

      {/* Card 6: Isolated Browser Session Controls */}
      <section className="rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
              <Shield className="h-3.5 w-3.5" /> Private Browser Session
            </div>
            <p className="mt-1.5 text-xs text-[#71717A]">
              Your tasks, calendar, and notes stay isolated to this browser (<code className="rounded bg-[#FAF9F6] px-1">{sessionId.slice(0, 12)}…</code>).
              {usage && (
                <span className="ml-1.5 text-[#52525B]">
                  · Credit guard: <b className="tabular-nums">{usage.daily_used}/{usage.daily_limit}</b> today ({usage.per_min_limit}/min max)
                </span>
              )}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleClearSession}
              disabled={sessionBusy}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-white px-3.5 py-1.5 text-xs font-semibold text-[#52525B] transition hover:border-rose-200 hover:text-rose-600 active:scale-95 disabled:opacity-50"
            >
              <Trash2 className="h-3.5 w-3.5" /> Clear My Data
            </button>
            <button
              onClick={handleNewSession}
              className="inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-zinc-800 active:scale-95"
            >
              <RefreshCw className="h-3.5 w-3.5" /> New Session
            </button>
          </div>
        </div>
        {sessionMsg && <p className="mt-2.5 text-xs font-medium text-emerald-700">{sessionMsg}</p>}
      </section>
      </>
      )}
    </div>
  )
}
