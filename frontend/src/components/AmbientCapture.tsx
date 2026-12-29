import { ArrowUp, Calendar, CheckCircle2, Download, ExternalLink, Loader2, Maximize2, MessageCircle, Mic, Minimize2, NotebookPen, Paperclip, Pause, Phone, Play, ShieldCheck, Square, UserPlus, Volume2, Wallet, X } from 'lucide-react'
import { useRef, useState } from 'react'
import type { AssistantReply, MicState } from '../types'
import { MochiAvatar, type MochiMood } from './MochiAvatar'

interface Props {
  micState: MicState
  onToggleMic: () => void
  onToggleMute: () => void
  audioPurgedCount: number
  onSendText: (text: string) => Promise<void>
  onUploadDoc: (file: File) => void
  busy: boolean
  sttMode: 'auto' | 'dictate' | 'saaras'
  onToggleSttMode: () => void
  assistantReply?: AssistantReply | null
  lastTranscript?: { text: string; outcome: string; source: 'voice' | 'text' } | null
  onDismissTranscript?: () => void
  onDismissReply?: () => void
  onSpeakReply?: (question: string) => void
  onContactSaved?: (name: string, phone: string) => Promise<void>
  mochiMood?: MochiMood
  mochiMessage?: string
  collisionCount?: number
  pendingCount?: number
  completedCount?: number
  notesCount?: number
  triageCount?: number
  onOpenTriage?: () => void
  onOpenCalendar?: () => void
}

const QUICK_CHIPS = [
  { label: 'Call Mamma', text: 'Call Mamma' },
  { label: 'Movie timings', text: 'Find movie timings for Interstellar today' },
  { label: 'Next task?', text: 'Next मेरा क्या काम है?' },
  { label: 'Evening?', text: 'Shaam ko kya kaam hai?' },
  { label: 'Polite filler', text: 'Haan yaar pakka, kabhi milte hain jaldi.' },
  { label: 'Save note', text: 'Note down gate code is 4419' },
  { label: 'Interview prep', text: 'Prepare an interview prep doc for my Razorpay Backend Intern interview.' },
]

export function AmbientCapture({
  micState,
  onToggleMic,
  onToggleMute,
  audioPurgedCount,
  onSendText,
  onUploadDoc,
  busy,
  sttMode,
  onToggleSttMode,
  assistantReply,
  lastTranscript,
  onDismissTranscript,
  onDismissReply,
  onSpeakReply,
  onContactSaved,
  mochiMood,
  mochiMessage,
  collisionCount = 0,
  pendingCount = 0,
  completedCount = 0,
  notesCount = 0,
  triageCount = 0,
  onOpenTriage,
  onOpenCalendar,
}: Props) {
  const [text, setText] = useState('')
  const [fullStage, setFullStage] = useState(false)
  const [newPhone, setNewPhone] = useState('')
  const [savingPhone, setSavingPhone] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim() || busy) return
    const payload = text.trim()
    setText('')
    await onSendText(payload)
  }

  const isOff = micState === 'OFF'
  const isListening = micState === 'LISTENING_SILENCE'
  const isHearing = micState === 'SPEECH_ACTIVE'
  const isMuted = micState === 'MUTED'

  const resolvedMood: MochiMood =
    mochiMood ||
    (isMuted ? 'muted' : isHearing || isListening || busy ? 'listen' : assistantReply ? 'talk' : 'idle')

  const stageBg: Record<MochiMood, string> = {
    idle: 'from-[#FFFDF7] via-[#FFFFFF] to-[#FAF6EE] border-[#EAE7E1]',
    listen: 'from-[#ECFDF5] via-[#FFFFFF] to-[#F0FDF4] border-emerald-200',
    talk: 'from-[#F0F9FF] via-[#FFFFFF] to-[#E0F2FE]/60 border-sky-200',
    filler: 'from-[#F4F4F5] via-[#FFFFFF] to-[#F4F4F5] border-zinc-200',
    clash: 'from-[#FFFBEB] via-[#FFFFFF] to-[#FEF3C7]/60 border-amber-200',
    nodelay: 'from-[#FFF1F2] via-[#FFFFFF] to-[#FFE4E6]/60 border-rose-200',
    proof: 'from-[#ECFDF5] via-[#FFFFFF] to-[#D1FAE5]/60 border-emerald-200',
    debrief: 'from-[#EEF2FF] via-[#FFFFFF] to-[#E0E7FF]/60 border-indigo-200',
    muted: 'from-[#F5F5F4] via-[#FFFFFF] to-[#F5F5F4] border-stone-200',
  }

  const bubbleTone: Record<MochiMood, string> = {
    idle: 'border-[#EAE7E1] bg-white text-[#27272A]',
    listen: 'border-emerald-200 bg-emerald-50/90 text-emerald-950',
    talk: 'border-sky-200 bg-sky-50/90 text-sky-950',
    filler: 'border-zinc-200 bg-zinc-100 text-zinc-700',
    clash: 'border-amber-200 bg-amber-50/90 text-amber-950',
    nodelay: 'border-rose-200 bg-rose-50/90 text-rose-900',
    proof: 'border-emerald-200 bg-emerald-50/90 text-emerald-950',
    debrief: 'border-indigo-200 bg-indigo-50/90 text-indigo-950',
    muted: 'border-stone-200 bg-stone-100 text-stone-700',
  }

  const moodMeta: Record<MochiMood, { label: string; dot: string; halo: string; pill: string }> = {
    idle: { label: 'Mochi · Ready', dot: 'bg-amber-400', halo: 'from-amber-200/45 via-amber-100/20 to-transparent', pill: 'text-amber-900 bg-amber-50/90 border-amber-200/70' },
    listen: { label: 'Mochi · Listening', dot: 'bg-emerald-500 animate-pulse', halo: 'from-emerald-300/50 via-emerald-100/25 to-transparent', pill: 'text-emerald-900 bg-emerald-50/90 border-emerald-200/80' },
    talk: { label: 'Mochi · Speaking', dot: 'bg-sky-500 animate-pulse', halo: 'from-sky-300/50 via-sky-100/25 to-transparent', pill: 'text-sky-900 bg-sky-50/90 border-sky-200/80' },
    filler: { label: 'Mochi · Filler Dropped', dot: 'bg-zinc-400', halo: 'from-zinc-200/45 via-zinc-100/20 to-transparent', pill: 'text-zinc-700 bg-zinc-100/90 border-zinc-200' },
    clash: { label: 'Mochi · Overlap Found', dot: 'bg-amber-500 animate-pulse', halo: 'from-amber-300/55 via-amber-100/25 to-transparent', pill: 'text-amber-950 bg-amber-100/85 border-amber-300/70' },
    nodelay: { label: 'Mochi · No-Delay Lock', dot: 'bg-rose-500 animate-pulse', halo: 'from-rose-300/50 via-rose-100/25 to-transparent', pill: 'text-rose-900 bg-rose-50/95 border-rose-200' },
    proof: { label: 'Mochi · Win Locked', dot: 'bg-emerald-500', halo: 'from-emerald-300/50 via-emerald-100/25 to-transparent', pill: 'text-emerald-900 bg-emerald-50/90 border-emerald-200' },
    debrief: { label: 'Mochi · Night Debrief', dot: 'bg-indigo-500', halo: 'from-indigo-300/45 via-indigo-100/20 to-transparent', pill: 'text-indigo-900 bg-indigo-50/90 border-indigo-200' },
    muted: { label: 'Mochi · Paused', dot: 'bg-stone-400', halo: 'from-stone-200/40 via-stone-100/15 to-transparent', pill: 'text-stone-700 bg-stone-100/90 border-stone-200' },
  }
  const activeMeta = moodMeta[resolvedMood]

  const defaultMessage = isOff
    ? 'Hey! I’m Mochi — tap me to listen quietly. I drop small talk & keep real promises.'
    : isHearing
      ? 'Catching what you said… keeping audio in RAM only.'
      : isMuted
        ? 'Paused for privacy — tap Resume whenever you’re ready.'
        : `Listening quietly · ${audioPurgedCount} clips wiped from RAM (0 bytes saved).`

  const speechText = mochiMessage || defaultMessage

  const sectionClasses = fullStage
    ? `fixed inset-0 z-40 flex flex-col justify-between bg-gradient-to-b ${stageBg[resolvedMood]} p-5 sm:p-8 overflow-y-auto transition-colors duration-500`
    : `animate-slide-up relative overflow-hidden rounded-3xl border bg-gradient-to-b ${stageBg[resolvedMood]} p-4 shadow-soft sm:p-6 transition-all duration-500`

  return (
    <section className={sectionClasses}>
      {/* Top Status & Focus Stage Toggle */}
      <div className="relative z-10 flex items-center justify-between gap-1.5">
        <div className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border border-black/5 bg-white/85 px-2.5 py-1 text-[10px] font-semibold text-[#52525B] shadow-sm backdrop-blur-sm">
          <ShieldCheck className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
          <span>{audioPurgedCount} wiped · 0B</span>
        </div>

        <div className={`hidden min-w-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider sm:inline-flex ${activeMeta.pill}`}>
          <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${activeMeta.dot}`} />
          <span className="truncate">{activeMeta.label}</span>
        </div>

        <button
          type="button"
          onClick={() => setFullStage((v) => !v)}
          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full border border-[#EAE7E1] bg-white/90 px-2.5 py-1 text-[10px] font-semibold text-[#18181B] shadow-sm transition hover:bg-white active:scale-95"
          title={fullStage ? 'Return to compact view' : 'Expand Mochi to full screen'}
        >
          {fullStage ? <Minimize2 className="h-3 w-3" /> : <Maximize2 className="h-3 w-3" />}
          <span>{fullStage ? 'Tasks' : 'Full Stage'}</span>
        </button>
      </div>

      {/* Dynamic Interactive Mochi Center Stage */}
      <div className={`relative z-10 flex flex-col items-center text-center ${fullStage ? 'my-auto py-6' : 'mt-3 sm:mt-4'}`}>
        {/* Live Mood Pill on Mobile */}
        <div className={`mb-2 inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider sm:hidden ${activeMeta.pill}`}>
          <span className={`h-1.5 w-1.5 rounded-full ${activeMeta.dot}`} />
          <span>{activeMeta.label}</span>
        </div>

        {/* Live Speech Bubble with Pointer Caret */}
        <div className="relative mb-2.5 max-w-md">
          <div
            className={`rounded-2xl border px-4 py-2 text-xs font-semibold leading-snug shadow-sm transition-all duration-300 sm:text-[13px] ${bubbleTone[resolvedMood]}`}
          >
            {speechText}
          </div>
          <span
            aria-hidden="true"
            className={`absolute -bottom-1.5 left-1/2 h-3 w-3 -translate-x-1/2 rotate-45 border-b border-r ${bubbleTone[resolvedMood]}`}
          />
        </div>

        {/* Ambient Breathing Halo + Mochi Avatar */}
        <div className="relative flex items-center justify-center py-1">
          <div
            aria-hidden="true"
            className={`pointer-events-none absolute rounded-full bg-gradient-radial ${activeMeta.halo} blur-2xl ${
              fullStage ? 'h-80 w-80' : 'h-56 w-56 sm:h-64 sm:w-64'
            } ${isHearing || isListening || busy || Boolean(assistantReply) ? 'animate-halo-active' : 'animate-halo-breathe'}`}
            style={{
              background:
                resolvedMood === 'listen' || resolvedMood === 'proof'
                  ? 'radial-gradient(circle, rgba(52,211,153,0.34) 0%, rgba(16,185,129,0.08) 52%, transparent 72%)'
                  : resolvedMood === 'talk'
                    ? 'radial-gradient(circle, rgba(56,189,248,0.32) 0%, rgba(14,165,233,0.08) 52%, transparent 72%)'
                    : resolvedMood === 'nodelay'
                      ? 'radial-gradient(circle, rgba(251,113,133,0.32) 0%, rgba(225,29,72,0.08) 52%, transparent 72%)'
                      : resolvedMood === 'debrief'
                        ? 'radial-gradient(circle, rgba(129,140,248,0.30) 0%, rgba(99,102,241,0.08) 52%, transparent 72%)'
                        : resolvedMood === 'filler' || resolvedMood === 'muted'
                          ? 'radial-gradient(circle, rgba(161,161,170,0.24) 0%, rgba(161,161,170,0.05) 55%, transparent 72%)'
                          : 'radial-gradient(circle, rgba(251,191,36,0.30) 0%, rgba(245,158,11,0.08) 52%, transparent 72%)',
            }}
          />
          {(isHearing || isListening) && (
            <span
              aria-hidden="true"
              className={`pointer-events-none absolute rounded-full border border-emerald-400/50 ${
                fullStage ? 'h-72 w-72' : 'h-48 w-48 sm:h-52 sm:w-52'
              } ${isHearing ? 'animate-ripple-fast' : 'animate-ripple'}`}
            />
          )}
          <div className="relative z-10 transition-transform duration-200 hover:scale-[1.03]">
            <MochiAvatar
              mood={resolvedMood}
              size={fullStage ? 310 : 210}
              onClick={onToggleMic}
              title={isOff ? 'Tap Mochi to start listening' : 'Tap Mochi to stop listening'}
            />
          </div>
        </div>

        {/* Unified Pill Dock Directly Under Mochi */}
        <div className="mt-1 inline-flex flex-wrap items-center justify-center gap-1.5 rounded-full border border-[#EAE7E1]/90 bg-white/85 p-1.5 shadow-sm backdrop-blur-sm">
          <button
            type="button"
            onClick={onToggleMic}
            className={`inline-flex items-center gap-1.5 rounded-full px-4 py-1.5 text-xs font-semibold transition active:scale-95 ${
              isOff
                ? 'bg-[#18181B] text-white shadow-sm hover:bg-zinc-800'
                : isHearing
                  ? 'bg-rose-600 text-white shadow-sm hover:bg-rose-700'
                  : 'bg-emerald-600 text-white shadow-sm hover:bg-emerald-700'
            }`}
          >
            {isOff ? <Mic className="h-3.5 w-3.5" /> : <Square className="h-3 w-3 fill-current" />}
            <span>{isOff ? 'Start Listening' : isHearing ? 'Listening…' : 'Stop Mic'}</span>
          </button>

          {!isOff && (
            <button
              type="button"
              onClick={onToggleMute}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1.5 text-xs font-semibold text-[#18181B] transition hover:bg-zinc-100 active:scale-95"
            >
              {isMuted ? <Play className="h-3 w-3" /> : <Pause className="h-3 w-3" />}
              {isMuted ? 'Resume' : 'Pause'}
            </button>
          )}

          <button
            type="button"
            onClick={onToggleSttMode}
            className="inline-flex items-center gap-1 rounded-full bg-[#FAF9F6] px-3 py-1.5 text-xs font-medium text-[#71717A] transition hover:bg-zinc-100 hover:text-[#18181B] active:scale-95"
            title="Switch between Auto-Detect (all 10+ Indian languages), Hinglish (Dictate), and Regional (Saaras)"
          >
            <span className="font-semibold text-[#18181B]">
              {sttMode === 'auto' ? 'Auto Lang' : sttMode === 'dictate' ? 'Hinglish' : 'Regional'}
            </span>
          </button>
        </div>

        {/* Live Day Glance Harmony Strip */}
        {(pendingCount > 0 || completedCount > 0 || collisionCount > 0 || notesCount > 0 || triageCount > 0) && (
          <div className="mt-2.5 flex flex-wrap items-center justify-center gap-1.5 text-[11px] font-semibold">
            {triageCount > 0 && onOpenTriage && (
              <button
                type="button"
                onClick={onOpenTriage}
                className="inline-flex items-center gap-1 rounded-full bg-[#18181B] px-2.5 py-0.5 text-white shadow-sm transition hover:bg-zinc-800 active:scale-95"
              >
                Pick Top 3 ({triageCount})
              </button>
            )}
            {pendingCount > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-0.5 text-[#52525B] ring-1 ring-[#EAE7E1]">
                {pendingCount} due
              </span>
            )}
            {completedCount > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50/90 px-2.5 py-0.5 text-emerald-700 ring-1 ring-emerald-200/70">
                <CheckCircle2 className="h-3 w-3" /> {completedCount} done
              </span>
            )}
            {collisionCount > 0 && onOpenCalendar && (
              <button
                type="button"
                onClick={() => {
                  setFullStage(false)
                  onOpenCalendar()
                }}
                className="inline-flex items-center gap-1 rounded-full bg-amber-500 px-2.5 py-0.5 text-white shadow-sm transition hover:bg-amber-600 active:scale-95"
              >
                <Calendar className="h-3 w-3" />
                {collisionCount} overlap{collisionCount > 1 ? 's' : ''}
              </button>
            )}
            {notesCount > 0 && (
              <span className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-0.5 text-[#52525B] ring-1 ring-[#EAE7E1]">
                <NotebookPen className="h-3 w-3 text-[#71717A]" /> {notesCount} note{notesCount > 1 ? 's' : ''}
              </span>
            )}
          </div>
        )}
      </div>

      {/* Friendly Quick Input Row */}
      <form onSubmit={handleSubmit} className="relative z-10 mt-4 flex items-center gap-2 rounded-full border border-[#EAE7E1] bg-white/95 p-1.5 shadow-sm transition focus-within:border-[#18181B]/40 focus-within:bg-white focus-within:shadow-md">
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.png,.jpg,.jpeg,.txt,.md"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) onUploadDoc(f)
            e.target.value = ''
          }}
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          disabled={busy}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[#71717A] transition hover:bg-zinc-100 hover:text-[#18181B] active:scale-95 disabled:opacity-40"
          title="Scan a PDF or notice photo"
        >
          <Paperclip className="h-4 w-4" />
        </button>

        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="Ask Mochi anything in Hindi, Hinglish, or English…"
          className="min-w-0 flex-1 bg-transparent px-1 text-sm text-[#18181B] placeholder-[#A1A1AA] outline-none"
        />

        <button
          type="submit"
          disabled={busy || !text.trim()}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#18181B] text-white transition hover:bg-zinc-800 active:scale-95 disabled:opacity-30"
          aria-label="Send"
        >
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ArrowUp className="h-4 w-4" />}
        </button>
      </form>

      {/* Single-Row Scrollable Quick-Prompt Rail with subtle edge fade */}
      <div className="relative z-10 mt-2.5">
        <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-0.5 pr-6">
          <span className="shrink-0 pr-0.5 text-[11px] font-medium text-[#A1A1AA]">Try:</span>
          {QUICK_CHIPS.map((c) => (
            <button
              key={c.label}
              type="button"
              disabled={busy}
              onClick={() => onSendText(c.text)}
              className="shrink-0 whitespace-nowrap rounded-full border border-[#EAE7E1] bg-white/90 px-3 py-1 text-[11px] font-medium text-[#52525B] transition hover:border-zinc-300 hover:bg-white hover:text-[#18181B] active:scale-95 disabled:opacity-40"
              title={c.text}
            >
              {c.label}
            </button>
          ))}
        </div>
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-y-0 right-0 w-8 bg-gradient-to-l from-white/95 to-transparent sm:hidden"
        />
      </div>

      {/* Subtle Keyboard & Privacy Affordance */}
      <p className="relative z-10 mt-2 text-center text-[10px] font-medium text-[#A1A1AA]">
        Enter to send · Space to pause mic · 0 bytes audio saved
      </p>

      {/* Latest "You said" transcript (shown even when no reply card was triggered) */}
      {!assistantReply && lastTranscript && (
        <div className="animate-slide-up relative z-10 mt-3 flex items-start justify-between gap-2 rounded-2xl border border-[#EAE7E1] bg-white/95 px-3.5 py-2.5 text-xs shadow-sm">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10px] font-bold uppercase tracking-wider text-[#71717A]">
                You {lastTranscript.source === 'voice' ? 'said' : 'typed'}
              </span>
              <span className="rounded-full bg-[#FAF9F6] px-2 py-0.5 text-[10px] font-semibold text-[#52525B] ring-1 ring-[#EAE7E1]">
                {lastTranscript.outcome}
              </span>
            </div>
            <p className="mt-0.5 text-[#18181B]">&ldquo;{lastTranscript.text}&rdquo;</p>
          </div>
          {onDismissTranscript && (
            <button
              type="button"
              onClick={onDismissTranscript}
              className="rounded-full p-1 text-[#A1A1AA] hover:bg-zinc-100 hover:text-[#18181B]"
              aria-label="Dismiss transcript"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      )}

      {/* Personal Assistant Reply Card */}
      {assistantReply && (
        <div className="animate-slide-up relative z-10 mt-4 rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4">
          {assistantReply.question && (
            <div className="mb-2.5 rounded-xl bg-white/80 px-3 py-1.5 text-[11px] text-[#52525B] ring-1 ring-emerald-100">
              <span className="mr-1.5 text-[9px] font-bold uppercase tracking-wider text-[#71717A]">
                You {lastTranscript?.source === 'voice' ? 'said' : 'asked'}
              </span>
              <span className="font-medium text-[#18181B]">&ldquo;{assistantReply.question}&rdquo;</span>
            </div>
          )}
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                  Mochi · Pakka
                </span>
                {assistantReply.tone && assistantReply.tone !== 'neutral' && (
                  <span className="rounded-full bg-white/90 px-2 py-0.5 text-[10px] font-semibold capitalize text-emerald-800 ring-1 ring-emerald-200">
                    {assistantReply.tone}
                  </span>
                )}
                {assistantReply.speak_decision === 'whisper_ui_only' && (
                  <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-900">
                    Silent note
                  </span>
                )}
                {assistantReply.social_scene && assistantReply.social_scene !== 'talking_to_pakka' && (
                  <span className="rounded-full bg-white/75 px-2 py-0.5 text-[10px] font-medium text-emerald-700 ring-1 ring-emerald-100">
                    {assistantReply.social_scene.replace('_', ' ')}
                  </span>
                )}
                {assistantReply.reply_language && (
                  <span className="rounded-full bg-white/80 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-emerald-700">
                    {assistantReply.reply_language}
                  </span>
                )}
                {assistantReply.tools_executed && assistantReply.tools_executed.length > 0 && (
                  <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                    {assistantReply.tools_executed.length} action{assistantReply.tools_executed.length > 1 ? 's' : ''}
                  </span>
                )}
              </div>
              <p className="mt-1 text-sm font-medium leading-relaxed text-[#18181B]">
                {assistantReply.answer}
              </p>
              {assistantReply.thought && (
                <details className="mt-1.5 text-[11px] text-emerald-900/75">
                  <summary className="cursor-pointer select-none font-semibold text-emerald-700 hover:text-emerald-900">
                    How Mochi reasoned
                  </summary>
                  <p className="mt-1 rounded-lg bg-white/75 px-2.5 py-1.5 leading-snug ring-1 ring-emerald-100">
                    {assistantReply.thought}
                    {assistantReply.tools_executed && assistantReply.tools_executed.length > 0 && (
                      <span className="mt-1 block font-mono text-[10px] text-emerald-700">
                        Tools: {assistantReply.tools_executed.join(', ')}
                      </span>
                    )}
                  </p>
                </details>
              )}

              {/* Executable 1-Tap Personal Assistant Actions (Call, WhatsApp, Links) */}
              {assistantReply.actions && assistantReply.actions.length > 0 && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {assistantReply.actions.map((act, idx) => (
                    <a
                      key={`${act.type}-${idx}`}
                      href={act.url}
                      target={act.type === 'call' ? undefined : '_blank'}
                      rel={act.type === 'call' ? undefined : 'noreferrer'}
                      className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-2 text-xs font-semibold shadow-sm transition active:scale-95 ${
                        act.type === 'call'
                          ? 'bg-[#18181B] text-white hover:bg-zinc-800'
                          : act.type === 'whatsapp'
                            ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                            : 'border border-[#EAE7E1] bg-white text-[#18181B] hover:bg-zinc-50'
                      }`}
                    >
                      {act.type === 'call' ? (
                        <Phone className="h-3.5 w-3.5" />
                      ) : act.type === 'whatsapp' ? (
                        <MessageCircle className="h-3.5 w-3.5" />
                      ) : (
                        <ExternalLink className="h-3.5 w-3.5" />
                      )}
                      <span>{act.label}</span>
                    </a>
                  ))}
                </div>
              )}

              {/* Inline Quick-Save Phone Form when contact isn't stored yet */}
              {assistantReply.missing_contact && onContactSaved && (
                <form
                  onSubmit={async (e) => {
                    e.preventDefault()
                    if (!newPhone.trim() || !assistantReply.missing_contact) return
                    setSavingPhone(true)
                    try {
                      await onContactSaved(assistantReply.missing_contact.name, newPhone.trim())
                      setNewPhone('')
                    } finally {
                      setSavingPhone(false)
                    }
                  }}
                  className="mt-3 flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 bg-white p-2.5"
                >
                  <UserPlus className="h-4 w-4 shrink-0 text-emerald-600" />
                  <input
                    type="tel"
                    value={newPhone}
                    onChange={(e) => setNewPhone(e.target.value)}
                    placeholder={`${assistantReply.missing_contact.name}'s phone (e.g. +919876543210)`}
                    className="min-w-[180px] flex-1 bg-transparent text-xs text-[#18181B] outline-none"
                  />
                  <button
                    type="submit"
                    disabled={savingPhone || !newPhone.trim()}
                    className="rounded-full bg-emerald-600 px-3 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
                  >
                    {savingPhone ? 'Saving…' : 'Save & Dial'}
                  </button>
                </form>
              )}
              {assistantReply.research_pack && (() => {
                const rp = assistantReply.research_pack
                return (
                  <div className="mt-3 space-y-2 rounded-xl border border-emerald-200 bg-white p-3">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                        {rp.category.replace('_', ' ')}
                      </span>
                      {rp.prep_doc_markdown && (
                        <button
                          type="button"
                          onClick={() => {
                            const blob = new Blob([rp.prep_doc_markdown || ''], { type: 'text/markdown' })
                            const url = URL.createObjectURL(blob)
                            const a = document.createElement('a')
                            a.href = url
                            a.download = 'pakka-interview-prep.md'
                            a.click()
                            URL.revokeObjectURL(url)
                          }}
                          className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-emerald-700"
                        >
                          <Download className="h-3 w-3" /> Download .md
                        </button>
                      )}
                    </div>
                    <p className="text-xs leading-relaxed text-[#52525B]">{rp.summary}</p>
                    <ol className="list-decimal space-y-1 pl-4 text-xs text-[#27272A]">
                      {rp.checklist.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ol>
                    {rp.prep_doc_markdown && (
                      <pre className="max-h-48 overflow-y-auto whitespace-pre-wrap rounded-lg bg-[#FAF9F6] p-2.5 font-sans text-xs leading-relaxed text-[#27272A]">
                        {rp.prep_doc_markdown}
                      </pre>
                    )}
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {rp.upi_link && (
                        <a
                          href={rp.upi_link}
                          className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white"
                        >
                          <Wallet className="h-3 w-3" /> Approve &amp; Pay (UPI)
                        </a>
                      )}
                      {rp.links.map((lk) => (
                        <a
                          key={lk.url}
                          href={lk.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-2.5 py-1 text-[10px] font-semibold text-[#18181B]"
                        >
                          <ExternalLink className="h-3 w-3" /> {lk.label}
                        </a>
                      ))}
                    </div>
                  </div>
                )
              })()}
              {assistantReply.tomorrow_free_slots.length > 0 && (
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] font-semibold text-emerald-700">Free tomorrow:</span>
                  {assistantReply.tomorrow_free_slots.slice(0, 3).map((s) => (
                    <span
                      key={s.start_iso}
                      className="rounded-full border border-emerald-200 bg-white px-2.5 py-0.5 font-mono text-[10px] font-medium text-emerald-900"
                    >
                      {s.label}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="flex shrink-0 items-center gap-1">
              {onSpeakReply && (
                <button
                  type="button"
                  onClick={() => onSpeakReply(assistantReply.question)}
                  className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-emerald-700 shadow-sm transition hover:bg-emerald-100 active:scale-90"
                  title="Speak answer via Bulbul"
                >
                  <Volume2 className="h-4 w-4" />
                </button>
              )}
              {onDismissReply && (
                <button
                  type="button"
                  onClick={onDismissReply}
                  className="flex h-8 w-8 items-center justify-center rounded-full text-emerald-600/70 hover:bg-emerald-100 hover:text-emerald-900"
                  aria-label="Dismiss"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
