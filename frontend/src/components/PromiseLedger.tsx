import {
  AlertTriangle,
  CalendarPlus,
  Check,
  ChevronDown,
  Clock,
  Cpu,
  Download,
  Languages,
  MessageSquare,
  RotateCcw,
  Zap,
} from 'lucide-react'
import { useState } from 'react'
import type { Commitment, LanguageInfo } from '../types'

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

function formatDue(iso?: string | null): string {
  if (!iso) return 'Anytime'
  try {
    const dt = new Date(iso)
    if (Number.isNaN(dt.getTime())) return iso
    return dt.toLocaleString('en-IN', {
      timeZone: 'Asia/Kolkata',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: true,
    })
  } catch {
    return iso
  }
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

  const items = tab === 'outbound' ? outbound : tab === 'inbound' ? inbound : softMaybe

  const tabs: Array<{ key: TabKey; label: string; count: number; accent: string }> = [
    { key: 'outbound', label: 'You Owe', count: outbound.length, accent: 'text-[#10B981]' },
    { key: 'inbound', label: 'Owed to You', count: inbound.length, accent: 'text-white' },
    { key: 'soft_maybe', label: 'Maybe', count: softMaybe.length, accent: 'text-[#F59E0B]' },
  ]

  return (
    <section className="flex h-full min-h-0 flex-col bg-black">
      <div className="flex items-stretch border-b border-[#262626]">
        {tabs.map((t) => {
          const active = tab === t.key
          return (
            <button
              key={t.key}
              onClick={() => setTab(t.key)}
              className={`flex flex-1 items-center justify-center gap-2 border-r border-[#262626] px-3 py-2.5 font-mono text-[11px] uppercase tracking-[0.12em] transition last:border-r-0 ${
                active ? 'bg-[#111111] text-white' : 'bg-black text-[#737373] hover:text-[#D4D4D4]'
              }`}
            >
              <span>{t.label}</span>
              <span className={`font-mono text-[10px] tabular-nums ${active ? t.accent : 'text-[#525252]'}`}>
                {t.count}
              </span>
            </button>
          )
        })}
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
        {items.length === 0 ? (
          <div className="flex h-64 flex-col items-center justify-center border border-dashed border-[#262626] p-6 text-center">
            <p className="font-mono text-xs uppercase tracking-widest text-[#737373]">Nothing here yet</p>
            <p className="mt-2 max-w-xs text-xs text-[#525252]">
              {tab === 'outbound' && 'Promises you make (Prism ≥80%) auto-schedule here with a ready draft.'}
              {tab === 'inbound' && 'Promises others owe you land here with a WhatsApp nudge link.'}
              {tab === 'soft_maybe' && 'Uncertain promises (40–79%) wait here so your calendar stays clean.'}
            </p>
          </div>
        ) : (
          items.map((c) => {
            const isSoft = c.status === 'soft_maybe'
            const isOpen = expandedId === c.id
            const targetLang = cardLang[c.id] || c.localized_lang || selectedLang
            const hasAlert = c.deferral_count >= 2 || Boolean(c.collision_with_id)

            return (
              <article
                key={c.id}
                className={`border bg-[#0D0D0D] p-3.5 transition ${
                  c.deferral_count >= 2
                    ? 'animate-pulse-crimson border-[#EF4444]'
                    : c.collision_with_id
                      ? 'border-[#EF4444]/70'
                      : isSoft
                        ? 'border-[#F59E0B]/40'
                        : 'border-[#262626]'
                }`}
              >
                {/* Clean Primary Row */}
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <h3 className="text-sm font-semibold leading-snug text-white">{c.title}</h3>
                    <div className="mt-1 flex flex-wrap items-center gap-2 font-mono text-[10px] text-[#737373]">
                      <span className="text-[#A3A3A3]">{c.counterparty || 'Self'}</span>
                      <span>·</span>
                      <span className="flex items-center gap-1 tabular-nums">
                        <Clock className="h-3 w-3" /> {formatDue(c.due_iso)}
                      </span>
                      {c.deferral_count > 0 && (
                        <span className={c.deferral_count >= 2 ? 'text-[#EF4444]' : 'text-[#F59E0B]'}>
                          · {c.deferral_count}× deferred
                        </span>
                      )}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 font-mono text-[10px] tabular-nums ${
                      isSoft ? 'text-[#F59E0B]' : 'text-[#10B981]'
                    }`}
                  >
                    {Math.round(c.sincerity_prob * 100)}%
                  </span>
                </div>

                {/* Alert strip only when truly needed */}
                {hasAlert && (
                  <div className="mt-2.5 flex items-center justify-between gap-2 border border-[#EF4444]/60 bg-[#EF4444]/10 px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[#EF4444]">
                    <span className="flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      {c.deferral_count >= 2 ? 'Reschedule Blocked — 2nd Deferral' : 'Overlaps another commitment'}
                    </span>
                    {c.deferral_count >= 2 && (
                      <button
                        onClick={() => onOpenCircuitBreaker(c)}
                        className="bg-[#EF4444] px-2 py-0.5 font-semibold text-black hover:bg-[#DC2626]"
                      >
                        60s Sprint
                      </button>
                    )}
                  </div>
                )}

                {/* Minimal 3-Button Action Row */}
                <div className="mt-3 flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider">
                  {isSoft ? (
                    <button
                      onClick={() => onConfirm(c.id)}
                      className="flex items-center gap-1 bg-[#F59E0B] px-2.5 py-1 font-semibold text-black hover:bg-[#D97706]"
                    >
                      <Check className="h-3 w-3" /> Lock It
                    </button>
                  ) : (
                    <button
                      onClick={() => onComplete(c.id)}
                      className="flex items-center gap-1 border border-[#10B981]/60 bg-[#10B981]/10 px-2.5 py-1 text-[#10B981] hover:bg-[#10B981] hover:text-black"
                    >
                      <Check className="h-3 w-3" /> Done
                    </button>
                  )}

                  {c.gcal_url && (
                    <a
                      href={c.gcal_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 border border-[#262626] px-2.5 py-1 text-[#D4D4D4] hover:border-white hover:text-white"
                    >
                      <CalendarPlus className="h-3 w-3" /> GCal
                    </a>
                  )}

                  <button
                    onClick={() => setExpandedId(isOpen ? null : c.id)}
                    className="ml-auto flex items-center gap-1 border border-[#262626] px-2.5 py-1 text-[#A3A3A3] hover:border-white hover:text-white"
                  >
                    <span>{isOpen ? 'Less' : 'Draft & Actions'}</span>
                    <ChevronDown className={`h-3 w-3 transition ${isOpen ? 'rotate-180' : ''}`} />
                  </button>
                </div>

                {/* Expandable Details */}
                {isOpen && (
                  <div className="mt-3 space-y-3 border-t border-[#262626] pt-3">
                    {c.cowork_draft_text && (
                      <div className="space-y-2">
                        <div className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">
                          Cowork First-Mile Draft
                        </div>
                        <pre className="whitespace-pre-wrap border border-[#262626] bg-black p-2.5 font-sans text-xs leading-relaxed text-[#E5E5E5]">
                          {c.cowork_draft_text}
                        </pre>
                        {c.cowork_draft_localized && (
                          <div className="border border-[#10B981]/40 bg-[#10B981]/5 p-2.5">
                            <span className="font-mono text-[9px] uppercase tracking-wider text-[#10B981]">
                              Mayura ({c.localized_lang})
                            </span>
                            <pre className="mt-1 whitespace-pre-wrap font-sans text-xs text-white">
                              {c.cowork_draft_localized}
                            </pre>
                          </div>
                        )}
                        <div className="flex flex-wrap items-center gap-2">
                          <select
                            value={targetLang}
                            onChange={(e) => setCardLang((prev) => ({ ...prev, [c.id]: e.target.value }))}
                            className="border border-[#262626] bg-black px-2 py-1 font-mono text-[10px] text-white outline-none"
                          >
                            {languages.map((l) => (
                              <option key={l.code} value={l.code} className="bg-black">
                                {l.native} ({l.code})
                              </option>
                            ))}
                          </select>
                          <button
                            onClick={() => onTranslate(c.id, targetLang)}
                            className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 font-mono text-[10px] uppercase text-white hover:border-white"
                          >
                            <Languages className="h-3 w-3" /> Translate
                          </button>
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider">
                      {!isSoft && (
                        <>
                          <button
                            onClick={() => onDefer(c.id)}
                            className="flex items-center gap-1 border border-[#262626] px-2 py-1 text-[#A3A3A3] hover:border-[#EF4444] hover:text-[#EF4444]"
                          >
                            <RotateCcw className="h-3 w-3" /> Defer
                          </button>
                          <button
                            onClick={() => onOpenCircuitBreaker(c)}
                            className="flex items-center gap-1 border border-[#262626] px-2 py-1 text-[#A3A3A3] hover:border-[#EF4444] hover:text-[#EF4444]"
                          >
                            <Zap className="h-3 w-3" /> 60s Sprint
                          </button>
                        </>
                      )}
                      {c.ics_payload && (
                        <a
                          href={`/api/commitments/${c.id}/ics`}
                          download={`pakka-${c.id}.ics`}
                          className="flex items-center gap-1 border border-[#262626] px-2 py-1 text-[#A3A3A3] hover:border-white hover:text-white"
                        >
                          <Download className="h-3 w-3" /> .ics
                        </a>
                      )}
                      {c.whatsapp_url && (
                        <a
                          href={c.whatsapp_url}
                          target="_blank"
                          rel="noreferrer"
                          className="flex items-center gap-1 border border-[#262626] px-2 py-1 text-[#A3A3A3] hover:border-[#10B981] hover:text-[#10B981]"
                        >
                          <MessageSquare className="h-3 w-3" /> WhatsApp
                        </a>
                      )}
                      <button
                        onClick={() => onVerify(c)}
                        className="flex items-center gap-1 border border-[#262626] px-2 py-1 text-[#737373] hover:border-white hover:text-white"
                      >
                        <Cpu className="h-3 w-3" /> Verify
                      </button>
                    </div>
                  </div>
                )}
              </article>
            )
          })
        )}
      </div>
    </section>
  )
}
