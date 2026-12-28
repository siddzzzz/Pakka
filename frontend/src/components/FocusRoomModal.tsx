import { Check, CheckCircle2, Eye, Pause, Play, RotateCcw, Sparkles, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import type { Commitment, SubtaskItem } from '../types'
import { playGentleChime, sendDesktopNotification } from '../utils/notifications'
import { MochiAvatar, type MochiMood } from './MochiAvatar'

interface Props {
  commitment: Commitment
  languageCode: string
  onClose: () => void
  onCompleted: (c: Commitment) => void
  onUpdated: () => void
  onNotify: (msg: string, tone?: 'emerald' | 'amber' | 'coral' | 'neutral') => void
}

const PRESETS = [5, 15, 25, 50]

export function FocusRoomModal({ commitment, languageCode, onClose, onCompleted, onUpdated, onNotify }: Props) {
  const [presetMin, setPresetMin] = useState(25)
  const [secondsLeft, setSecondsLeft] = useState(25 * 60)
  const [running, setRunning] = useState(false)
  const [subtasks, setSubtasks] = useState<SubtaskItem[]>(commitment.subtasks || [])
  const [breakingDown, setBreakingDown] = useState(false)
  const [distractions, setDistractions] = useState(0)
  const [driftGuard, setDriftGuard] = useState(true)
  const [driftBanner, setDriftBanner] = useState<string | null>(null)
  const [mochiMood, setMochiMood] = useState<MochiMood>('idle')
  const [mochiLine, setMochiLine] = useState(`Just one focus sprint on "${commitment.title}". Start when you're ready!`)
  const [finishing, setFinishing] = useState(false)
  const hiddenAtRef = useRef<number | null>(null)

  const totalSec = presetMin * 60
  const pct = Math.max(0, Math.min(100, ((totalSec - secondsLeft) / Math.max(1, totalSec)) * 100))
  const radius = 104
  const circumference = 2 * Math.PI * radius
  const dashOffset = circumference * (1 - pct / 100)

  const doneSteps = subtasks.filter((s) => s.done).length
  const stepPct = subtasks.length ? Math.round((doneSteps / subtasks.length) * 100) : 0

  // Countdown tick
  useEffect(() => {
    if (!running) return
    const id = window.setInterval(() => {
      setSecondsLeft((s) => {
        if (s <= 1) {
          setRunning(false)
          playGentleChime('win')
          sendDesktopNotification('Focus Sprint Complete!', `Nice work on "${commitment.title}". Mark it done or take a 5-min break!`)
          setMochiMood('proof')
          setMochiLine('Sprint complete! Ready to mark it done or go one more round?')
          return 0
        }
        return s - 1
      })
    }, 1000)
    return () => window.clearInterval(id)
  }, [running, commitment.title])

  // Gentle Tab-Drift Guard (Page Visibility API — 0 surveillance, 100% browser local)
  useEffect(() => {
    if (!driftGuard || !running) return
    const onVis = () => {
      if (document.hidden) {
        hiddenAtRef.current = Date.now()
      } else if (hiddenAtRef.current) {
        const awaySec = Math.round((Date.now() - hiddenAtRef.current) / 1000)
        hiddenAtRef.current = null
        if (awaySec >= 20) {
          setDistractions((d) => d + 1)
          playGentleChime('drift')
          sendDesktopNotification('Welcome back to Pakka', `Still on "${commitment.title}"? Let's take just the next step!`)
          setMochiMood('clash')
          const msg = `Welcome back! You stepped away for ${awaySec}s — no guilt, just pick up one tiny step right here.`
          setMochiLine(msg)
          setDriftBanner(msg)
        }
      }
    }
    document.addEventListener('visibilitychange', onVis)
    return () => document.removeEventListener('visibilitychange', onVis)
  }, [driftGuard, running, commitment.title])

  function pickPreset(mins: number) {
    setPresetMin(mins)
    setSecondsLeft(mins * 60)
    setRunning(false)
    setMochiMood('idle')
    setMochiLine(`Locked for ${mins} focused minutes. Press Start whenever you're ready.`)
  }

  async function handleBreakDown() {
    setBreakingDown(true)
    try {
      const res = await api.decomposeCommitment(commitment.id, languageCode)
      setSubtasks(res.subtasks)
      setMochiMood('talk')
      setMochiLine('Split into tiny micro-steps! Start with Step 1 — it takes just 2 minutes.')
      onUpdated()
    } catch (err) {
      onNotify(`Could not break down: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setBreakingDown(false)
    }
  }

  async function handleToggleStep(stepId: string) {
    try {
      const res = await api.toggleSubtask(commitment.id, stepId)
      setSubtasks(res.subtasks)
      if (res.all_done) {
        playGentleChime('win')
        setMochiMood('proof')
        setMochiLine('Every single step checked off! Tap Finish Task to lock your win.')
      } else {
        setMochiMood('proof')
        setMochiLine('Nice momentum — keep going!')
      }
      onUpdated()
    } catch {
      // ignore
    }
  }

  function handleDistracted() {
    setDistractions((d) => d + 1)
    setRunning(true)
    playGentleChime('drift')
    setMochiMood('listen')
    setDriftBanner(null)
    setMochiLine('Caught yourself — that counts as a win! Take one deep breath and do just 60 seconds on the current step.')
  }

  async function handleFinish() {
    setFinishing(true)
    try {
      await api.completeCommitment(commitment.id)
      playGentleChime('win')
      setMochiMood('proof')
      onCompleted(commitment)
      onClose()
    } finally {
      setFinishing(false)
    }
  }

  const mm = String(Math.floor(secondsLeft / 60)).padStart(2, '0')
  const ss = String(secondsLeft % 60).padStart(2, '0')

  return (
    <div className="fixed inset-0 z-50 flex flex-col justify-between overflow-y-auto bg-gradient-to-b from-[#FAF9F6] via-white to-[#F2FBF6] p-5 sm:p-8">
      {/* Top Bar */}
      <div className="mx-auto flex w-full max-w-2xl items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="rounded-full bg-[#18181B] px-3 py-1 text-[11px] font-bold text-white">Focus Room</span>
          <button
            type="button"
            onClick={() => setDriftGuard((v) => !v)}
            className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
              driftGuard ? 'bg-emerald-100 text-emerald-800' : 'bg-zinc-100 text-zinc-500'
            }`}
            title="Gentle alert when you leave this tab for >20s mid-sprint"
          >
            <Eye className="h-3 w-3" /> Drift Guard: {driftGuard ? 'On' : 'Off'}
          </button>
          {distractions > 0 && (
            <span className="rounded-full bg-amber-100 px-2.5 py-1 text-[10px] font-semibold text-amber-900">
              {distractions} refocus{distractions > 1 ? 'es' : ''}
            </span>
          )}
        </div>
        <button
          onClick={onClose}
          className="flex h-9 w-9 items-center justify-center rounded-full border border-[#EAE7E1] bg-white text-[#52525B] hover:bg-zinc-100 hover:text-[#18181B]"
          aria-label="Exit Focus Room"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Main Stage */}
      <div className="mx-auto my-auto flex w-full max-w-xl flex-col items-center py-6 text-center">
        <p className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">Single-Task Sprint</p>
        <h2 className="mt-1 text-xl font-extrabold tracking-tight text-[#18181B] sm:text-2xl">{commitment.title}</h2>

        {driftBanner && (
          <div className="mt-3 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-2 text-xs font-semibold text-amber-950">
            {driftBanner}
          </div>
        )}

        {/* Mochi inside Circular Countdown Ring */}
        <div className="relative mt-5 flex h-60 w-60 items-center justify-center">
          <svg className="absolute inset-0 -rotate-90" viewBox="0 0 240 240">
            <circle cx="120" cy="120" r={radius} stroke="#E5E7EB" strokeWidth="10" fill="none" />
            <circle
              cx="120"
              cy="120"
              r={radius}
              stroke="#10B981"
              strokeWidth="10"
              strokeLinecap="round"
              fill="none"
              strokeDasharray={circumference}
              strokeDashoffset={dashOffset}
              className="transition-all duration-700"
            />
          </svg>
          <MochiAvatar mood={running ? 'listen' : mochiMood} size={156} onClick={() => setRunning((r) => !r)} />
        </div>

        <div className="mt-1 font-mono text-4xl font-extrabold tracking-tight tabular-nums text-[#18181B]">
          {mm}:{ss}
        </div>
        <p className="mt-1.5 max-w-md text-xs font-medium text-[#52525B]">{mochiLine}</p>

        {/* Preset durations */}
        <div className="mt-4 flex flex-wrap items-center justify-center gap-1.5">
          {PRESETS.map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => pickPreset(m)}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                presetMin === m
                  ? 'bg-[#18181B] text-white'
                  : 'border border-[#EAE7E1] bg-white text-[#52525B] hover:border-zinc-300'
              }`}
            >
              {m}m
            </button>
          ))}
        </div>

        {/* Transport controls */}
        <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
          <button
            type="button"
            onClick={() => {
              setRunning((r) => !r)
              setDriftBanner(null)
              setMochiMood((m) => (running ? m : 'listen'))
            }}
            className={`inline-flex items-center gap-1.5 rounded-full px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition active:scale-95 ${
              running ? 'bg-amber-500 hover:bg-amber-600' : 'bg-emerald-600 hover:bg-emerald-700'
            }`}
          >
            {running ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 fill-current" />}
            {running ? 'Pause' : 'Start Sprint'}
          </button>
          <button
            type="button"
            onClick={() => pickPreset(presetMin)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-full border border-[#EAE7E1] bg-white text-[#52525B] hover:bg-zinc-50"
            title="Reset timer"
          >
            <RotateCcw className="h-4 w-4" />
          </button>
          <button
            type="button"
            onClick={handleDistracted}
            className="rounded-full border border-amber-200 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-900 transition hover:bg-amber-100"
          >
            I got distracted
          </button>
          <button
            type="button"
            disabled={finishing}
            onClick={handleFinish}
            className="inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-4 py-2 text-xs font-semibold text-white transition hover:bg-zinc-800 disabled:opacity-50"
          >
            <CheckCircle2 className="h-4 w-4" /> {finishing ? 'Saving…' : 'Finish Task'}
          </button>
        </div>

        {/* Micro-Steps Checklist inside Focus Room */}
        <div className="mt-6 w-full rounded-2xl border border-[#EAE7E1] bg-white p-4 text-left shadow-sm">
          <div className="flex items-center justify-between gap-2">
            <div>
              <span className="text-xs font-bold text-[#18181B]">Micro-Steps</span>
              {subtasks.length > 0 && (
                <span className="ml-2 text-[11px] font-semibold text-emerald-700">{stepPct}% done</span>
              )}
            </div>
            <button
              type="button"
              disabled={breakingDown}
              onClick={handleBreakDown}
              className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-[11px] font-semibold text-emerald-800 hover:bg-emerald-100 disabled:opacity-40"
            >
              <Sparkles className="h-3 w-3" /> {breakingDown ? 'Splitting…' : subtasks.length ? 'Re-split' : 'Break Down'}
            </button>
          </div>
          {subtasks.length > 0 && (
            <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-zinc-100">
              <div className="h-full rounded-full bg-emerald-500 transition-all duration-300" style={{ width: `${stepPct}%` }} />
            </div>
          )}
          <div className="mt-3 space-y-1.5">
            {subtasks.length === 0 ? (
              <p className="text-xs text-[#A1A1AA]">Feeling stuck? Tap <b>Break Down</b> to turn this into 2-minute steps.</p>
            ) : (
              subtasks.map((st) => (
                <button
                  key={st.id}
                  type="button"
                  onClick={() => handleToggleStep(st.id)}
                  className="flex w-full items-center gap-2.5 rounded-xl border border-[#F0EDE8] px-3 py-2 text-left text-xs transition hover:bg-[#FAF9F6]"
                >
                  <span
                    className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-full border ${
                      st.done ? 'border-emerald-600 bg-emerald-600 text-white' : 'border-zinc-300 bg-white'
                    }`}
                  >
                    {st.done && <Check className="h-3 w-3" />}
                  </span>
                  <span className={`flex-1 ${st.done ? 'text-[#A1A1AA] line-through' : 'font-medium text-[#18181B]'}`}>
                    {st.text}
                  </span>
                  <span className="rounded-full bg-zinc-100 px-2 py-0.5 font-mono text-[10px] text-[#71717A]">
                    {st.minutes}m
                  </span>
                </button>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
