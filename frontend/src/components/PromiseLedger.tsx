import {
  AlertTriangle,
  CalendarPlus,
  Check,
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
  if (!iso) return 'UNSPECIFIED'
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
  const [expandedDraft, setExpandedDraft] = useState<string | null>(null)
  const [cardLang, setCardLang] = useState<Record<string, string>>({})

  const items = tab === 'outbound' ? outbound : tab === 'inbound' ? inbound : softMaybe

  const tabs: Array<{ key: TabKey; label: string; count: number; accent: string }> = [
    { key: 'outbound', label: 'YOU OWE', count: outbound.length, accent: 'text-[#10B981]' },
    { key: 'inbound', label: 'OWED TO YOU', count: inbound.length, accent: 'text-white' },
    { key: 'soft_maybe', label: '1-TAP CONFIRM', count: softMaybe.length, accent: 'text-[#F59E0B]' },
  ]

  return (
    <section className="flex h-full min-h-0 flex-col bg-black">
      {/* Split Tabs */}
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
              <span className={`border border-[#262626] px-1.5 py-0.5 text-[10px] tabular-nums ${active ? t.accent : ''}`}>
                {t.count}
              </span>
            </button>
          )
        })}
      </div>

      {/* Cards */}
      <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
        {items.length === 0 ? (
          <div className="flex h-64 flex-col items-center justify-center border border-dashed border-[#262626] p-6 text-center">
            <p className="font-mono text-xs uppercase tracking-widest text-[#737373]">No commitments in this bucket</p>
            <p className="mt-2 max-w-xs text-xs text-[#525252]">
              {tab === 'outbound' && 'Hard promises you make (Prism ≥80%) are auto-scheduled here with Cowork drafts.'}
              {tab === 'inbound' && 'Promises others owe you land here with overdue WhatsApp follow-up links.'}
              {tab === 'soft_maybe' && 'Borderline promises (Prism 40–79%) wait here so your calendar stays spam-free.'}
            </p>
          </div>
        ) : (
          items.map((c) => {
            const isDanger = c.deferral_count >= 2 || Boolean(c.collision_with_id)
            const isSoft = c.status === 'soft_maybe'
            const isDraftOpen = expandedDraft === c.id
            const targetLang = cardLang[c.id] || c.localized_lang || selectedLang

            return (
              <article
                key={c.id}
                className={`border bg-[#0E0E0E] p-3.5 transition ${
                  c.deferral_count >= 2
                    ? 'animate-pulse-crimson border-[#EF4444]'
                    : c.collision_with_id
                      ? 'border-[#EF4444]/80'
                      : isSoft
                        ? 'border-[#F59E0B]/50'
                        : 'border-[#262626]'
                }`}
              >
                {/* Header */}
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[10px] uppercase tracking-wider">
                      <span
                        className={
                          c.direction === 'outbound' ? 'text-[#10B981]' : 'text-[#D4D4D4]'
                        }
                      >
                        {c.direction === 'outbound' ? 'OUTBOUND' : 'INBOUND'}
                      </span>
                      <span className="text-[#525252]">•</span>
                      <span className="text-[#A3A3A3]">{c.counterparty || 'Self'}</span>
                      <span className="text-[#525252]">•</span>
                      <span className="tabular-nums text-[#737373]">
                        PRISM {Math.round(c.sincerity_prob * 100)}%
                      </span>
                    </div>
                    <h3 className="mt-1 text-sm font-semibold leading-snug text-white">{c.title}</h3>
                  </div>

                  {/* Right status tags */}
                  <div className="flex shrink-0 flex-col items-end gap-1 font-mono text-[10px]">
                    <span className="flex items-center gap-1 border border-[#262626] px-1.5 py-0.5 tabular-nums text-[#D4D4D4]">
                      <Clock className="h-3 w-3 text-[#737373]" />
                      {formatDue(c.due_iso)}
                    </span>
                    {c.deferral_count > 0 && (
                      <span
                        className={`border px-1.5 py-0.5 tabular-nums ${
                          c.deferral_count >= 2
                            ? 'border-[#EF4444] bg-[#EF4444]/10 text-[#EF4444]'
                            : 'border-[#F59E0B]/60 text-[#F59E0B]'
                        }`}
                      >
                        DEFERRED {c.deferral_count}×
                      </span>
                    )}
                  </div>
                </div>

                {/* Alerts */}
                {isDanger && (
                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border border-[#EF4444]/60 bg-[#EF4444]/10 px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[#EF4444]">
                    <span className="flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      {c.deferral_count >= 2
                        ? `CIRCUIT BREAKER ARMED (${Math.round(c.deferral_risk_prob * 100)}% LOOP RISK)`
                        : `SCHEDULE COLLISION DETECTED`}
                    </span>
                    {c.deferral_count >= 2 && (
                      <button
                        onClick={() => onOpenCircuitBreaker(c)}
                        className="border border-[#EF4444] bg-[#EF4444] px-2 py-0.5 font-semibold text-black hover:bg-[#DC2626]"
                      >
                        Launch 60s Sprint
                      </button>
                    )}
                  </div>
                )}

                {/* Cowork First-Mile Draft */}
                {(c.cowork_draft_text || c.cowork_draft_localized) && (
                  <div className="mt-3 border border-[#262626] bg-[#080808]">
                    <button
                      onClick={() => setExpandedDraft(isDraftOpen ? null : c.id)}
                      className="flex w-full items-center justify-between px-2.5 py-1.5 font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3] hover:text-white"
                    >
                      <span>Cowork First-Mile Action Pack</span>
                      <span>{isDraftOpen ? 'HIDE' : 'EXPAND'}</span>
                    </button>
                    {isDraftOpen && (
                      <div className="space-y-2 border-t border-[#262626] p-2.5 text-xs leading-relaxed text-[#D4D4D4]">
                        <pre className="whitespace-pre-wrap font-sans text-xs text-[#E5E5E5]">
                          {c.cowork_draft_text}
                        </pre>
                        {c.cowork_draft_localized && (
                          <div className="border-t border-[#262626] pt-2">
                            <span className="font-mono text-[10px] uppercase tracking-wider text-[#10B981]">
                              Mayura ({c.localized_lang})
                            </span>
                            <pre className="mt-1 whitespace-pre-wrap font-sans text-xs text-white">
                              {c.cowork_draft_localized}
                            </pre>
                          </div>
                        )}
                        {/* Inline Mayura Language Switcher */}
                        <div className="flex items-center gap-2 pt-1">
                          <select
                            value={targetLang}
                            onChange={(e) => setCardLang((prev) => ({ ...prev, [c.id]: e.target.value }))}
                            className="border border-[#262626] bg-black px-2 py-1 font-mono text-[10px] text-white outline-none"
                          >
                            {languages.map((l) => (
                              <option key={l.code} value={l.code} className="bg-black">
                                {l.code} · {l.native}
                              </option>
                            ))}
                          </select>
                          <button
                            onClick={() => onTranslate(c.id, targetLang)}
                            className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-white hover:border-white"
                          >
                            <Languages className="h-3 w-3" /> Translate
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Actions Row */}
                <div className="mt-3 flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider">
                  {isSoft ? (
                    <button
                      onClick={() => onConfirm(c.id)}
                      className="flex items-center gap-1 border border-[#F59E0B] bg-[#F59E0B] px-2.5 py-1 font-semibold text-black hover:bg-[#D97706]"
                    >
                      <Check className="h-3 w-3" /> Lock &amp; Draft
                    </button>
                  ) : (
                    <>
                      <button
                        onClick={() => onComplete(c.id)}
                        className="flex items-center gap-1 border border-[#10B981]/60 bg-[#10B981]/10 px-2 py-1 text-[#10B981] hover:bg-[#10B981] hover:text-black"
                      >
                        <Check className="h-3 w-3" /> Done
                      </button>

                      <button
                        onClick={() => onDefer(c.id)}
                        className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 text-[#D4D4D4] hover:border-[#EF4444] hover:text-[#EF4444]"
                        title="Test deferral loop & Circuit Breaker"
                      >
                        <RotateCcw className="h-3 w-3" /> Defer
                      </button>

                      <button
                        onClick={() => onOpenCircuitBreaker(c)}
                        className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 text-[#D4D4D4] hover:border-[#EF4444] hover:text-[#EF4444]"
                        title="Launch 60s Voice Agent Circuit Breaker"
                      >
                        <Zap className="h-3 w-3" /> 60s Sprint
                      </button>
                    </>
                  )}

                  {c.gcal_url && (
                    <a
                      href={c.gcal_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 text-[#A3A3A3] hover:border-white hover:text-white"
                    >
                      <CalendarPlus className="h-3 w-3" /> GCal
                    </a>
                  )}

                  {c.ics_payload && (
                    <a
                      href={`/api/commitments/${c.id}/ics`}
                      download={`pakka-${c.id}.ics`}
                      className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 text-[#A3A3A3] hover:border-white hover:text-white"
                    >
                      <Download className="h-3 w-3" /> .ics
                    </a>
                  )}

                  {c.whatsapp_url && (
                    <a
                      href={c.whatsapp_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 border border-[#262626] bg-[#111111] px-2 py-1 text-[#A3A3A3] hover:border-[#10B981] hover:text-[#10B981]"
                    >
                      <MessageSquare className="h-3 w-3" /> WA
                    </a>
                  )}

                  <button
                    onClick={() => onVerify(c)}
                    className="ml-auto flex items-center gap-1 border border-[#262626] bg-[#080808] px-2 py-1 text-[#737373] hover:border-white hover:text-white"
                    title="Cross-verify with Token Factory models (Qwen / Gemma / DeepSeek)"
                  >
                    <Cpu className="h-3 w-3" /> Verify
                  </button>
                </div>
              </article>
            )
          })
        )}
      </div>
    </section>
  )
}
