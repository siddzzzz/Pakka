import {
  AlertCircle,
  CalendarPlus,
  Check,
  ChevronDown,
  Clock,
  Copy,
  Download,
  ExternalLink,
  Languages,
  Loader2,
  Mail,
  MessageCircle,
  Mic,
  Pencil,
  Play,
  RotateCcw,
  Search,
  Share2,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
  User,
  UserPlus,
  Wallet,
  Zap,
} from 'lucide-react'
import { useState } from 'react'
import { API_BASE, api, getSessionId } from '../api'
import type { Commitment, LanguageInfo, ResearchPack } from '../types'
import { playBase64Audio } from '../utils/audio'

type TabKey = 'outbound' | 'inbound' | 'soft_maybe'

interface Props {
  outbound: Commitment[]
  inbound: Commitment[]
  softMaybe: Commitment[]
  completed?: Commitment[]
  languages: LanguageInfo[]
  selectedLang: string
  onConfirm: (id: string) => void
  onComplete: (id: string) => void
  onDefer: (id: string) => void
  onTranslate: (id: string, lang: string) => void
  onOpenCircuitBreaker: (c: Commitment) => void
  onVerify: (c: Commitment) => void
  onStartFocus?: (c: Commitment) => void
  onSharePact?: (c: Commitment) => void
  onDelete?: (c: Commitment) => void
  onRefresh?: () => void
  onNotify?: (msg: string, tone?: 'emerald' | 'amber' | 'coral' | 'neutral') => void
  nowDate?: Date
}

function isImportantTask(title: string): boolean {
  const low = title.toLowerCase()
  return [
    'tuition', 'tution', 'coaching', 'class', 'lecture', 'exam', 'test', 'quiz',
    'viva', 'interview', 'doctor', 'hospital', 'clinic', 'flight', 'train',
    'submission', 'submit', 'deadline', 'capstone', 'bill', 'tax',
    'ट्यूशन', 'क्लास', 'परीक्षा', 'एग्जाम', 'इंटरव्यू', 'डॉक्टर',
  ].some((k) => low.includes(k))
}

function formatFriendlyDue(iso?: string | null, nowRef?: Date, durationMinutes?: number): string {
  if (!iso) return 'Anytime'
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  const now = nowRef || new Date()
  const fmt = (d: Date) =>
    new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
  const dayKey = fmt(dt)
  const todayKey = fmt(now)
  const tmrwKey = fmt(new Date(now.getTime() + 86400000))
  const yestKey = fmt(new Date(now.getTime() - 86400000))
  const fmtT = (d: Date) =>
    d.toLocaleTimeString('en-IN', {
      timeZone: 'Asia/Kolkata',
      hour: 'numeric',
      minute: '2-digit',
      hour12: true,
    })
  const time = fmtT(dt)
  const dur = durationMinutes && durationMinutes > 60 ? durationMinutes : 0
  const spanSuffix = dur
    ? ` – ${fmtT(new Date(dt.getTime() + dur * 60000))} (${dur % 60 === 0 ? `${dur / 60}h` : `${(dur / 60).toFixed(1)}h`})`
    : ''
  if (dayKey === todayKey) return `Today, ${time}${spanSuffix}`
  if (dayKey === tmrwKey) return `Tomorrow, ${time}${spanSuffix}`
  if (dayKey === yestKey) return `Yesterday, ${time}${spanSuffix}`
  const dateLabel = dt.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', month: 'short', day: 'numeric' })
  return `${dateLabel}, ${time}${spanSuffix}`
}

function isPastDue(iso?: string | null, nowRef?: Date): boolean {
  if (!iso) return false
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return false
  return dt.getTime() < (nowRef || new Date()).getTime()
}

export function PromiseLedger({
  outbound,
  inbound,
  softMaybe,
  completed = [],
  languages,
  selectedLang,
  onConfirm,
  onComplete,
  onDefer,
  onTranslate,
  onOpenCircuitBreaker,
  onVerify,
  onStartFocus,
  onSharePact,
  onDelete,
  onRefresh,
  onNotify,
  nowDate,
}: Props) {
  const [tab, setTab] = useState<TabKey>('outbound')
  const [filterKey, setFilterKey] = useState<'all' | 'today' | 'overdue' | 'important'>('all')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [cardLang, setCardLang] = useState<Record<string, string>>({})
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [researchPacks, setResearchPacks] = useState<Record<string, ResearchPack>>({})
  const [researchingId, setResearchingId] = useState<string | null>(null)
  const [proofBusyId, setProofBusyId] = useState<string | null>(null)
  const [proofMsg, setProofMsg] = useState<Record<string, { ok: boolean; text: string }>>({})
  const [voiceBusyId, setVoiceBusyId] = useState<string | null>(null)
  const [pingOpenId, setPingOpenId] = useState<string | null>(null)
  const [pingFriend, setPingFriend] = useState('')
  const [breakingId, setBreakingId] = useState<string | null>(null)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editDraft, setEditDraft] = useState<{ title: string; due_local: string; duration_minutes: number; recurrence_rule: string }>({
    title: '',
    due_local: '',
    duration_minutes: 60,
    recurrence_rule: '',
  })
  const [winsOpen, setWinsOpen] = useState(false)

  function openEdit(c: Commitment) {
    if (editingId === c.id) {
      setEditingId(null)
      return
    }
    const localDue = c.due_iso ? c.due_iso.slice(0, 16) : ''
    setEditDraft({
      title: c.title,
      due_local: localDue,
      duration_minutes: c.duration_minutes || 60,
      recurrence_rule: c.recurrence_rule || '',
    })
    setEditingId(c.id)
  }

  async function saveEdit(c: Commitment) {
    if (!editDraft.title.trim()) return
    try {
      const res = await api.updateCommitment(c.id, {
        title: editDraft.title.trim(),
        due_iso: editDraft.due_local ? `${editDraft.due_local}:00+05:30` : null,
        duration_minutes: editDraft.duration_minutes,
        recurrence_rule: editDraft.recurrence_rule || null,
      })
      setEditingId(null)
      if (res.procrastination_warning?.warn) {
        onNotify?.(res.procrastination_warning.message, 'amber')
      } else {
        onNotify?.('Updated task!', 'emerald')
      }
      onRefresh?.()
    } catch (err) {
      onNotify?.(`Update failed: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  async function handleBreakDown(c: Commitment) {
    setBreakingId(c.id)
    try {
      await api.decomposeCommitment(c.id, cardLang[c.id] || selectedLang)
      onNotify?.('Broke into tiny micro-steps — start Step 1!', 'emerald')
      onRefresh?.()
    } catch (err) {
      onNotify?.(`Break down error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setBreakingId(null)
    }
  }

  async function handleToggleSubtask(c: Commitment, stepId: string) {
    try {
      const res = await api.toggleSubtask(c.id, stepId)
      if (res.all_done) {
        onNotify?.('All micro-steps done — tap the circle to lock your win!', 'emerald')
      }
      onRefresh?.()
    } catch {
      // ignore
    }
  }

  async function handleProofUpload(id: string, file: File, lang: string) {
    setProofBusyId(id)
    try {
      const res = await api.verifyProof(id, file, lang)
      setProofMsg((prev) => ({ ...prev, [id]: { ok: res.verified, text: res.summary } }))
      onNotify?.(res.verified ? 'Proof verified — marked done!' : 'Proof unclear — try a clearer receipt', res.verified ? 'emerald' : 'amber')
      onRefresh?.()
    } catch (err) {
      onNotify?.(`Proof check failed: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setProofBusyId(null)
    }
  }

  async function handleVoiceNote(c: Commitment, lang: string) {
    setVoiceBusyId(c.id)
    try {
      const res = await api.generateVoiceNote(c.id, lang)
      if (!res.audio_base64) {
        onNotify?.('Could not synthesize voice note', 'coral')
        return
      }
      playBase64Audio(res.audio_base64, res.audio_format || 'mp3', { force: true })
      const bin = atob(res.audio_base64)
      const bytes = new Uint8Array(bin.length)
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
      const file = new File([bytes], res.filename, { type: 'audio/mpeg' })

      const nav = navigator as Navigator & { canShare?: (d: { files: File[] }) => boolean; share?: (d: { files: File[]; text?: string }) => Promise<void> }
      if (nav.canShare && nav.canShare({ files: [file] }) && nav.share) {
        await nav.share({ files: [file], text: res.translated_text }).catch(() => {})
      } else {
        const url = URL.createObjectURL(file)
        const a = document.createElement('a')
        a.href = url
        a.download = res.filename
        a.click()
        URL.revokeObjectURL(url)
      }
      onNotify?.(`Voice note ready (${lang}) — share straight to WhatsApp!`, 'emerald')
    } catch (err) {
      onNotify?.(`Voice note error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    } finally {
      setVoiceBusyId(null)
    }
  }

  async function handleAccountabilityPing(c: Commitment, lang: string) {
    if (!pingFriend.trim()) return
    try {
      const res = await api.accountabilityPing(c.id, pingFriend.trim(), lang)
      setPingOpenId(null)
      setPingFriend('')
      window.open(res.whatsapp_url, '_blank', 'noopener,noreferrer')
      onNotify?.(`Looped in ${res.friend_name} for accountability!`, 'emerald')
      onRefresh?.()
    } catch (err) {
      onNotify?.(`Ping error: ${err instanceof Error ? err.message : 'error'}`, 'coral')
    }
  }

  async function handleResearch(id: string) {
    setResearchingId(id)
    try {
      const pack = await api.researchCommitment(id)
      setResearchPacks((prev) => ({ ...prev, [id]: pack }))
    } finally {
      setResearchingId(null)
    }
  }

  const rawItems = tab === 'outbound' ? outbound : tab === 'inbound' ? inbound : softMaybe
  const todayIsoKey = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(nowDate || new Date())
  const items = rawItems.filter((c) => {
    if (filterKey === 'all') return true
    if (filterKey === 'important') return isImportantTask(c.title)
    if (filterKey === 'overdue') return isPastDue(c.due_iso, nowDate)
    if (filterKey === 'today') {
      if (!c.due_iso) return false
      const d = new Date(c.due_iso)
      if (Number.isNaN(d.getTime())) return false
      const k = new Intl.DateTimeFormat('en-CA', {
        timeZone: 'Asia/Kolkata',
        year: 'numeric',
        month: '2-digit',
        day: '2-digit',
      }).format(d)
      return k === todayIsoKey
    }
    return true
  })

  const tabs: Array<{ key: TabKey; label: string; count: number; badgeCls: string }> = [
    { key: 'outbound', label: 'You Owe', count: outbound.length, badgeCls: 'bg-emerald-100 text-emerald-700' },
    { key: 'inbound', label: 'Owed to You', count: inbound.length, badgeCls: 'bg-zinc-200 text-zinc-700' },
    { key: 'soft_maybe', label: 'Maybe', count: softMaybe.length, badgeCls: 'bg-amber-100 text-amber-700' },
  ]

  function handleCopy(id: string, text?: string | null) {
    if (!text) return
    navigator.clipboard?.writeText(text).catch(() => {})
    setCopiedId(id)
    window.setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800)
  }

  return (
    <section className="space-y-3">
      {/* Soft Pill Switcher */}
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 overflow-x-auto no-scrollbar py-0.5">
          {tabs.map((t) => {
            const active = tab === t.key
            return (
              <button
                key={t.key}
                onClick={() => setTab(t.key)}
                className={`flex shrink-0 items-center gap-2 rounded-full px-3.5 py-2 text-xs font-semibold transition-all active:scale-95 ${
                  active
                    ? 'bg-[#18181B] text-white shadow-sm'
                    : 'border border-[#EAE7E1] bg-white text-[#52525B] hover:border-zinc-300 hover:text-[#18181B]'
                }`}
              >
                <span>{t.label}</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${
                    active ? 'bg-white/20 text-white' : t.badgeCls
                  }`}
                >
                  {t.count}
                </span>
              </button>
            )
          })}
        </div>
      </div>

      {/* Compact Quick Filters when list grows */}
      {rawItems.length >= 4 && (
        <div className="no-scrollbar flex items-center gap-1.5 overflow-x-auto pb-0.5">
          {(
            [
              { key: 'all', label: 'All' },
              { key: 'today', label: 'Today' },
              { key: 'overdue', label: 'Overdue' },
              { key: 'important', label: 'No delay' },
            ] as const
          ).map((f) => (
            <button
              key={f.key}
              type="button"
              onClick={() => setFilterKey(f.key)}
              className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                filterKey === f.key
                  ? 'bg-zinc-900/10 text-[#18181B]'
                  : 'text-[#71717A] hover:bg-zinc-100 hover:text-[#18181B]'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      )}

      {/* Cards */}
      {items.length === 0 ? (
        <div className="animate-slide-up rounded-3xl border border-dashed border-[#D6D3CD] bg-white/60 p-8 text-center">
          <p className="text-sm font-semibold text-[#52525B]">All clear here</p>
          <p className="mx-auto mt-1 max-w-xs text-xs leading-relaxed text-[#A1A1AA]">
            {tab === 'outbound' && 'Promises you make show up here automatically with a ready-to-send draft.'}
            {tab === 'inbound' && 'Things others promised you appear here so you never forget to follow up.'}
            {tab === 'soft_maybe' && 'Uncertain plans wait here quietly until you decide to lock them in.'}
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {items.map((c, idx) => {
            const isSoft = c.status === 'soft_maybe'
            const isOpen = expandedId === c.id
            const targetLang = cardLang[c.id] || c.localized_lang || selectedLang
            const hasConflict = Boolean(c.collision_with_id)
            const isCircuit = c.deferral_count >= 2

            return (
              <article
                key={c.id}
                style={{ animationDelay: `${idx * 40}ms` }}
                className={`animate-slide-up overflow-hidden rounded-2xl border bg-white transition-all duration-200 hover:shadow-soft ${
                  isCircuit
                    ? 'animate-conflict-pulse border-rose-300'
                    : hasConflict
                      ? 'border-rose-200'
                      : isSoft
                        ? 'border-amber-200/90'
                        : 'border-[#EAE7E1]'
                }`}
              >
                <div className="flex items-start gap-3.5 p-4">
                  {/* Left Circular Action Button */}
                  {isSoft ? (
                    <button
                      onClick={() => onConfirm(c.id)}
                      className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-amber-400 bg-amber-50 text-amber-600 transition hover:bg-amber-400 hover:text-white active:scale-90"
                      title="Lock this promise into your schedule"
                    >
                      <Check className="h-3.5 w-3.5 stroke-[2.5]" />
                    </button>
                  ) : (
                    <button
                      onClick={() => onComplete(c.id)}
                      className="group mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border-2 border-zinc-300 bg-white text-transparent transition hover:border-emerald-500 hover:bg-emerald-500 hover:text-white active:scale-90"
                      title="Mark done"
                    >
                      <Check className="h-3.5 w-3.5 stroke-[2.5]" />
                    </button>
                  )}

                  {/* Content */}
                  <div className="min-w-0 flex-1">
                    <button
                      onClick={() => setExpandedId(isOpen ? null : c.id)}
                      className="block w-full text-left"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="text-[15px] font-semibold leading-snug text-[#18181B]">{c.title}</h3>
                        <ChevronDown
                          className={`mt-1 h-4 w-4 shrink-0 text-[#A1A1AA] transition-transform duration-200 ${
                            isOpen ? 'rotate-180 text-[#18181B]' : ''
                          }`}
                        />
                      </div>

                      <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs text-[#71717A]">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3.5 w-3.5 text-[#A1A1AA]" />
                          {formatFriendlyDue(c.due_iso, nowDate, c.duration_minutes)}
                        </span>
                        {!isSoft && isPastDue(c.due_iso, nowDate) && (
                          <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-semibold text-rose-700">
                            Overdue
                          </span>
                        )}
                        {c.counterparty && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[#FAF9F6] px-2 py-0.5 text-[11px] font-medium text-[#52525B]">
                            <User className="h-3 w-3 text-[#A1A1AA]" />
                            {c.counterparty}
                          </span>
                        )}
                        {isSoft && (
                          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                            Maybe
                          </span>
                        )}
                        {isImportantTask(c.title) && (
                          <span className="rounded-full bg-zinc-900 px-2 py-0.5 text-[10px] font-semibold text-white">
                            No delay
                          </span>
                        )}
                        {c.recurrence_rule && (
                          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold capitalize text-amber-800 ring-1 ring-amber-200">
                            {c.streak_count ? `🔥 ${c.streak_count}d · ` : ''}
                            {c.recurrence_rule}
                          </span>
                        )}
                        {c.external_uid && (
                          <span className="rounded-full bg-sky-50 px-2 py-0.5 text-[10px] font-semibold text-sky-700">
                            Synced
                          </span>
                        )}
                        {c.deferral_count === 1 && (
                          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                            Deferred once
                          </span>
                        )}
                        {c.proof_verified && (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700">
                            <ShieldCheck className="h-3 w-3" /> Proof verified
                          </span>
                        )}
                        {c.accountability_friend && (
                          <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                            Witness: {c.accountability_friend}
                          </span>
                        )}
                      </div>
                    </button>

                    {/* Soft Coral Warning Strip ONLY on conflict or 2nd deferral */}
                    {(isCircuit || hasConflict) && (
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700">
                        <span className="flex items-center gap-1.5 font-medium">
                          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                          {isCircuit
                            ? 'Paused after 2 delays — let’s do a quick 60s start'
                            : 'Overlaps another item on your calendar'}
                        </span>
                        {isCircuit && (
                          <button
                            onClick={() => onOpenCircuitBreaker(c)}
                            className="rounded-full bg-rose-600 px-3 py-1 text-[11px] font-semibold text-white transition hover:bg-rose-700 active:scale-95"
                          >
                            Start 60s
                          </button>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* Smoothly Expandable Action Drawer */}
                {isOpen && (
                  <div className="space-y-3 border-t border-[#F0EDE8] bg-[#FAF9F6]/70 px-4 py-3.5">
                    {c.cowork_draft_text && (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] font-semibold uppercase tracking-wider text-[#71717A]">
                            Ready Draft
                          </span>
                          <button
                            onClick={() => handleCopy(c.id, c.cowork_draft_localized || c.cowork_draft_text)}
                            className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-1 text-[11px] font-medium text-[#52525B] shadow-sm transition hover:text-[#18181B]"
                          >
                            <Copy className="h-3 w-3" />
                            {copiedId === c.id ? 'Copied!' : 'Copy'}
                          </button>
                        </div>
                        <p className="whitespace-pre-wrap rounded-xl border border-[#EAE7E1] bg-white p-3 text-xs leading-relaxed text-[#27272A]">
                          {c.cowork_draft_text}
                        </p>

                        {c.cowork_draft_localized && (
                          <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
                            <span className="text-[10px] font-semibold uppercase tracking-wider text-emerald-700">
                              Translated ({c.localized_lang})
                            </span>
                            <p className="mt-1 whitespace-pre-wrap text-xs leading-relaxed text-emerald-950">
                              {c.cowork_draft_localized}
                            </p>
                          </div>
                        )}

                        <div className="flex flex-wrap items-center gap-2 pt-0.5">
                          <select
                            value={targetLang}
                            onChange={(e) => setCardLang((prev) => ({ ...prev, [c.id]: e.target.value }))}
                            className="rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1 text-[11px] font-medium text-[#18181B] outline-none"
                          >
                            {languages.map((l) => (
                              <option key={l.code} value={l.code}>
                                {l.native}
                              </option>
                            ))}
                          </select>
                          <button
                            onClick={() => onTranslate(c.id, targetLang)}
                            className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1 text-[11px] font-semibold text-[#18181B] transition hover:border-zinc-300 active:scale-95"
                          >
                            <Languages className="h-3 w-3" /> Translate
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Clean Action Pills */}
                    <div className="flex flex-wrap items-center gap-1.5 pt-1">
                      {!isSoft && onStartFocus && (
                        <button
                          type="button"
                          onClick={() => onStartFocus(c)}
                          className="inline-flex items-center gap-1 rounded-full bg-[#18181B] px-3 py-1.5 text-[11px] font-semibold text-white shadow-sm transition hover:bg-zinc-800 active:scale-95"
                        >
                          <Play className="h-3 w-3 fill-current" /> Start Now
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={breakingId === c.id}
                        onClick={() => handleBreakDown(c)}
                        className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1.5 text-[11px] font-semibold text-emerald-800 transition hover:bg-emerald-100 disabled:opacity-40"
                      >
                        <Sparkles className="h-3 w-3" /> {breakingId === c.id ? 'Splitting…' : c.subtasks?.length ? 'Re-split' : 'Break Down'}
                      </button>
                      {onSharePact && (
                        <button
                          type="button"
                          onClick={() => onSharePact(c)}
                          className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-emerald-300 hover:text-emerald-700"
                        >
                          <Share2 className="h-3 w-3" /> Pact
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => openEdit(c)}
                        className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-zinc-300 hover:text-[#18181B]"
                        title="Edit title, time, duration, or repeat"
                      >
                        <Pencil className="h-3 w-3" /> Edit
                      </button>
                      {onDelete && (
                        <button
                          type="button"
                          onClick={() => onDelete(c)}
                          className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1.5 text-[11px] font-medium text-[#71717A] transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                          title="Delete task"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      )}
                      {c.whatsapp_url && (
                        <a
                          href={c.whatsapp_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3 py-1.5 text-[11px] font-semibold text-white transition hover:bg-emerald-700 active:scale-95"
                        >
                          <MessageCircle className="h-3.5 w-3.5" /> WhatsApp
                        </a>
                      )}
                      {c.gcal_url && (
                        <a
                          href={c.gcal_url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-semibold text-[#18181B] transition hover:border-zinc-300 active:scale-95"
                        >
                          <CalendarPlus className="h-3.5 w-3.5" /> Calendar
                        </a>
                      )}
                      {c.ics_payload && (
                        <a
                          href={`${API_BASE}/api/commitments/${c.id}/ics?session_id=${encodeURIComponent(getSessionId())}`}
                          download={`pakka-${c.id}.ics`}
                          className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:text-[#18181B]"
                        >
                          <Download className="h-3.5 w-3.5" /> .ics
                        </a>
                      )}
                      {!isSoft && (
                        <>
                          <button
                            onClick={() => onDefer(c.id)}
                            className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-rose-300 hover:text-rose-600"
                          >
                            <RotateCcw className="h-3 w-3" /> Defer
                          </button>
                          <button
                            onClick={() => onOpenCircuitBreaker(c)}
                            className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-rose-300 hover:text-rose-600"
                          >
                            <Zap className="h-3 w-3" /> 60s Sprint
                          </button>
                        </>
                      )}
                      <button
                        onClick={() => handleResearch(c.id)}
                        disabled={researchingId === c.id}
                        className="inline-flex items-center gap-1 rounded-full bg-[#18181B] px-3 py-1.5 text-[11px] font-semibold text-white transition hover:bg-zinc-800 active:scale-95 disabled:opacity-50"
                        title="Research official portals, checklist & safe UPI link"
                      >
                        {researchingId === c.id ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Search className="h-3.5 w-3.5" />
                        )}
                        {researchingId === c.id ? 'Prepping…' : 'Research & Prep'}
                      </button>
                      <button
                        onClick={() => handleVoiceNote(c, targetLang)}
                        disabled={voiceBusyId === c.id}
                        className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-emerald-300 hover:text-emerald-700 disabled:opacity-50"
                        title="Translate & send as a WhatsApp voice note"
                      >
                        {voiceBusyId === c.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Mic className="h-3.5 w-3.5" />}
                        Voice Note
                      </button>
                      {!isSoft && (
                        <>
                          <label className="inline-flex cursor-pointer items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-emerald-300 hover:text-emerald-700">
                            {proofBusyId === c.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Upload className="h-3.5 w-3.5" />}
                            {proofBusyId === c.id ? 'Checking…' : 'Proof'}
                            <input
                              type="file"
                              accept="image/*,.pdf"
                              className="hidden"
                              onChange={(e) => {
                                const f = e.target.files?.[0]
                                if (f) handleProofUpload(c.id, f, targetLang)
                                e.target.value = ''
                              }}
                            />
                          </label>
                          <button
                            onClick={() => setPingOpenId(pingOpenId === c.id ? null : c.id)}
                            className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B] transition hover:border-indigo-300 hover:text-indigo-700"
                            title="Loop in a friend on WhatsApp"
                          >
                            <UserPlus className="h-3.5 w-3.5" /> Loop Friend
                          </button>
                        </>
                      )}
                      <button
                        onClick={() => onVerify(c)}
                        className="ml-auto inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1.5 text-[11px] font-medium text-[#71717A] transition hover:text-[#18181B]"
                        title="Double-check with multiple AI models"
                      >
                        <Sparkles className="h-3 w-3" /> Check
                      </button>
                    </div>

                    {c.subtasks && c.subtasks.length > 0 && (() => {
                      const doneN = c.subtasks.filter((s) => s.done).length
                      const pct = Math.round((doneN / c.subtasks.length) * 100)
                      return (
                        <div className="space-y-1.5 rounded-2xl border border-[#EAE7E1] bg-white p-3">
                          <div className="flex items-center justify-between text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                            <span>Micro-Steps</span>
                            <span>{doneN}/{c.subtasks.length} ({pct}%)</span>
                          </div>
                          <div className="h-1.5 overflow-hidden rounded-full bg-zinc-100">
                            <div className="h-full rounded-full bg-emerald-500 transition-all duration-300" style={{ width: `${pct}%` }} />
                          </div>
                          <div className="space-y-1 pt-0.5">
                            {c.subtasks.map((st) => (
                              <button
                                key={st.id}
                                type="button"
                                onClick={() => handleToggleSubtask(c, st.id)}
                                className="flex w-full items-center gap-2 rounded-lg px-1.5 py-1 text-left text-xs transition hover:bg-[#FAF9F6]"
                              >
                                <span
                                  className={`flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
                                    st.done ? 'border-emerald-600 bg-emerald-600 text-white' : 'border-zinc-300 bg-white'
                                  }`}
                                >
                                  {st.done && <Check className="h-2.5 w-2.5" />}
                                </span>
                                <span className={`flex-1 ${st.done ? 'text-[#A1A1AA] line-through' : 'text-[#18181B]'}`}>
                                  {st.text}
                                </span>
                                <span className="font-mono text-[10px] text-[#A1A1AA]">{st.minutes}m</span>
                              </button>
                            ))}
                          </div>
                        </div>
                      )
                    })()}

                    {editingId === c.id && (
                      <div className="space-y-2 rounded-2xl border border-[#EAE7E1] bg-white p-3">
                        <input
                          value={editDraft.title}
                          onChange={(e) => setEditDraft((d) => ({ ...d, title: e.target.value }))}
                          className="w-full rounded-lg border border-[#EAE7E1] bg-[#FAF9F6] px-2.5 py-1.5 text-xs outline-none focus:border-[#18181B]"
                          placeholder="Task title"
                        />
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                          <input
                            type="datetime-local"
                            value={editDraft.due_local}
                            onChange={(e) => setEditDraft((d) => ({ ...d, due_local: e.target.value }))}
                            className="rounded-lg border border-[#EAE7E1] bg-[#FAF9F6] px-2 py-1.5 text-[11px] outline-none"
                          />
                          <select
                            value={editDraft.duration_minutes}
                            onChange={(e) => setEditDraft((d) => ({ ...d, duration_minutes: Number(e.target.value) }))}
                            className="rounded-lg border border-[#EAE7E1] bg-[#FAF9F6] px-2 py-1.5 text-[11px] outline-none"
                          >
                            <option value={30}>30 min</option>
                            <option value={45}>45 min</option>
                            <option value={60}>1 hour</option>
                            <option value={90}>1.5 hours</option>
                            <option value={120}>2 hours</option>
                            <option value={180}>3 hours</option>
                          </select>
                          <select
                            value={editDraft.recurrence_rule}
                            onChange={(e) => setEditDraft((d) => ({ ...d, recurrence_rule: e.target.value }))}
                            className="rounded-lg border border-[#EAE7E1] bg-[#FAF9F6] px-2 py-1.5 text-[11px] outline-none"
                          >
                            <option value="">One-time</option>
                            <option value="daily">Daily</option>
                            <option value="weekdays">Weekdays</option>
                            <option value="weekly">Weekly</option>
                            <option value="monthly">Monthly</option>
                          </select>
                        </div>
                        <div className="flex justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            className="rounded-full border border-[#EAE7E1] bg-white px-3 py-1 text-[11px] font-medium text-[#52525B]"
                          >
                            Cancel
                          </button>
                          <button
                            type="button"
                            onClick={() => saveEdit(c)}
                            className="rounded-full bg-[#18181B] px-3.5 py-1 text-[11px] font-semibold text-white hover:bg-zinc-800"
                          >
                            Save Changes
                          </button>
                        </div>
                      </div>
                    )}

                    {proofMsg[c.id] && (
                      <div
                        className={`rounded-xl px-3 py-2 text-xs ${
                          proofMsg[c.id].ok ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'
                        }`}
                      >
                        {proofMsg[c.id].text}
                      </div>
                    )}

                    {pingOpenId === c.id && (
                      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50/70 p-2.5">
                        <input
                          value={pingFriend}
                          onChange={(e) => setPingFriend(e.target.value)}
                          placeholder="Friend's name (e.g. Kabir)"
                          className="min-w-[160px] flex-1 rounded-lg border border-indigo-200 bg-white px-2.5 py-1.5 text-xs outline-none"
                        />
                        <button
                          type="button"
                          onClick={() => handleAccountabilityPing(c, targetLang)}
                          className="rounded-full bg-indigo-600 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-indigo-700"
                        >
                          Send Stakes on WA
                        </button>
                      </div>
                    )}

                    {/* Research & Action Pack Card */}
                    {researchPacks[c.id] && (() => {
                      const rp = researchPacks[c.id]
                      return (
                        <div className="animate-slide-up space-y-2.5 rounded-2xl border border-[#EAE7E1] bg-white p-3.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[10px] font-bold uppercase tracking-wider text-[#18181B]">
                              Action Pack · {rp.category.replace('_', ' ')}
                            </span>
                            {rp.amount_inr && (
                              <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-mono text-[10px] font-bold text-emerald-700">
                                ₹{rp.amount_inr.toLocaleString('en-IN')}
                              </span>
                            )}
                          </div>
                          <p className="text-xs leading-relaxed text-[#52525B]">{rp.summary}</p>
                          <ol className="list-decimal space-y-1 pl-4 text-xs text-[#27272A]">
                            {rp.checklist.map((step, i) => (
                              <li key={i}>{step}</li>
                            ))}
                          </ol>
                          {rp.docs_needed.length > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {rp.docs_needed.map((d) => (
                                <span
                                  key={d}
                                  className="rounded-full bg-[#FAF9F6] px-2 py-0.5 text-[10px] font-medium text-[#52525B]"
                                >
                                  Keep ready: {d}
                                </span>
                              ))}
                            </div>
                          )}
                          {rp.prep_doc_markdown && (
                            <div className="space-y-2 border-t border-[#F0EDE8] pt-2.5">
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">
                                  Interview Prep Brief
                                </span>
                                <button
                                  type="button"
                                  onClick={() => {
                                    const blob = new Blob([rp.prep_doc_markdown || ''], { type: 'text/markdown' })
                                    const url = URL.createObjectURL(blob)
                                    const a = document.createElement('a')
                                    a.href = url
                                    a.download = `pakka-prep-${c.id}.md`
                                    a.click()
                                    URL.revokeObjectURL(url)
                                  }}
                                  className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-emerald-700"
                                >
                                  <Download className="h-3 w-3" /> Download .md
                                </button>
                              </div>
                              <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] p-3 font-sans text-xs leading-relaxed text-[#27272A]">
                                {rp.prep_doc_markdown}
                              </pre>
                            </div>
                          )}
                          <div className="flex flex-wrap items-center gap-1.5 pt-1">
                            {rp.upi_link && (
                              <a
                                href={rp.upi_link}
                                className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-emerald-700"
                              >
                                <Wallet className="h-3.5 w-3.5" /> Approve &amp; Pay (UPI)
                              </a>
                            )}
                            {rp.links.map((lk) => (
                              <a
                                key={lk.url}
                                href={lk.url}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-1.5 text-[11px] font-semibold text-[#18181B] hover:bg-zinc-100"
                              >
                                <ExternalLink className="h-3 w-3" /> {lk.label}
                              </a>
                            ))}
                            <a
                              href={rp.mailto_link}
                              className="inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-3 py-1.5 text-[11px] font-medium text-[#52525B]"
                            >
                              <Mail className="h-3 w-3" /> Email
                            </a>
                          </div>
                          <p className="text-[10px] text-[#A1A1AA]">{rp.safety_note}</p>
                        </div>
                      )
                    })()}
                  </div>
                )}
              </article>
            )
          })}
        </div>
      )}

      {/* Celebratory Done Today Wins Strip */}
      {completed.length > 0 && (
        <div className="overflow-hidden rounded-2xl border border-emerald-200 bg-emerald-50/60">
          <button
            type="button"
            onClick={() => setWinsOpen((v) => !v)}
            className="flex w-full items-center justify-between px-4 py-2.5 text-left text-xs font-semibold text-emerald-900 hover:bg-emerald-50"
          >
            <span>Done &amp; Kept ({completed.length}) — nice work!</span>
            <ChevronDown className={`h-4 w-4 transition-transform ${winsOpen ? 'rotate-180' : ''}`} />
          </button>
          {winsOpen && (
            <div className="space-y-1.5 border-t border-emerald-200/60 p-3">
              {completed.slice(0, 8).map((w) => (
                <div key={w.id} className="flex items-center justify-between gap-2 rounded-xl bg-white/85 px-3 py-2 text-xs">
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-white">
                      <Check className="h-2.5 w-2.5" />
                    </span>
                    <span className="truncate font-medium text-[#52525B] line-through">{w.title}</span>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5 text-[10px]">
                    {w.proof_verified && (
                      <span className="rounded-full bg-emerald-100 px-2 py-0.5 font-semibold text-emerald-800">Verified</span>
                    )}
                    {w.streak_count && w.streak_count > 0 ? (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 font-semibold text-amber-900">🔥 {w.streak_count}d</span>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
