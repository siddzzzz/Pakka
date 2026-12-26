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
  RotateCcw,
  Search,
  Sparkles,
  User,
  Wallet,
  Zap,
} from 'lucide-react'
import { useState } from 'react'
import { API_BASE, api, getSessionId } from '../api'
import type { Commitment, LanguageInfo, ResearchPack } from '../types'

type TabKey = 'outbound' | 'inbound' | 'soft_maybe'

interface Props {
  outbound: Commitment[]
  inbound: Commitment[]
  softMaybe: Commitment[]
  languages: LanguageInfo[]
  selectedLang: string
  onConfirm: (id: string) => void
  onComplete: (id: string) => void
  onDefer: (id: string) => void
  onTranslate: (id: string, lang: string) => void
  onOpenCircuitBreaker: (c: Commitment) => void
  onVerify: (c: Commitment) => void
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

function formatFriendlyDue(iso?: string | null): string {
  if (!iso) return 'Anytime'
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return iso
  const now = new Date()
  const fmt = (d: Date) =>
    new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
  const dayKey = fmt(dt)
  const todayKey = fmt(now)
  const tmrwKey = fmt(new Date(now.getTime() + 86400000))
  const time = dt.toLocaleTimeString('en-IN', {
    timeZone: 'Asia/Kolkata',
    hour: 'numeric',
    minute: '2-digit',
    hour12: true,
  })
  if (dayKey === todayKey) return `Today, ${time}`
  if (dayKey === tmrwKey) return `Tomorrow, ${time}`
  const dateLabel = dt.toLocaleDateString('en-IN', { timeZone: 'Asia/Kolkata', month: 'short', day: 'numeric' })
  return `${dateLabel}, ${time}`
}

export function PromiseLedger({
  outbound,
  inbound,
  softMaybe,
  languages,
  selectedLang,
  onConfirm,
  onComplete,
  onDefer,
  onTranslate,
  onOpenCircuitBreaker,
  onVerify,
}: Props) {
  const [tab, setTab] = useState<TabKey>('outbound')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [cardLang, setCardLang] = useState<Record<string, string>>({})
  const [copiedId, setCopiedId] = useState<string | null>(null)
  const [researchPacks, setResearchPacks] = useState<Record<string, ResearchPack>>({})
  const [researchingId, setResearchingId] = useState<string | null>(null)

  async function handleResearch(id: string) {
    setResearchingId(id)
    try {
      const pack = await api.researchCommitment(id)
      setResearchPacks((prev) => ({ ...prev, [id]: pack }))
    } finally {
      setResearchingId(null)
    }
  }

  const items = tab === 'outbound' ? outbound : tab === 'inbound' ? inbound : softMaybe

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
                          {formatFriendlyDue(c.due_iso)}
                        </span>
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
                        {c.deferral_count === 1 && (
                          <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-700">
                            Deferred once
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
                        onClick={() => onVerify(c)}
                        className="ml-auto inline-flex items-center gap-1 rounded-full border border-[#EAE7E1] bg-white px-2.5 py-1.5 text-[11px] font-medium text-[#71717A] transition hover:text-[#18181B]"
                        title="Double-check with multiple AI models"
                      >
                        <Sparkles className="h-3 w-3" /> Check
                      </button>
                    </div>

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
    </section>
  )
}
