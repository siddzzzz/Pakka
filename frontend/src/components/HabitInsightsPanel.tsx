import { ArrowRight, MessageCircle, Phone, Play, Plus, Shield, Sparkles, Trash2, UserPlus, Wrench, Zap } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import type { ContactItem, CustomToolItem, ExcusesMirrorResponse, GapSuggestionResponse, IfThenRuleItem, TrustMemoryResponse } from '../types'

interface Props {
  refreshSignal?: number
  onNotify: (msg: string, tone?: 'emerald' | 'amber' | 'coral' | 'neutral') => void
}

export function HabitInsightsPanel({ refreshSignal = 0, onNotify }: Props) {
  const [trust, setTrust] = useState<TrustMemoryResponse | null>(null)
  const [mirror, setMirror] = useState<ExcusesMirrorResponse | null>(null)
  const [rules, setRules] = useState<IfThenRuleItem[]>([])
  const [contacts, setContacts] = useState<ContactItem[]>([])
  const [customTools, setCustomTools] = useState<CustomToolItem[]>([])
  const [gap, setGap] = useState<GapSuggestionResponse | null>(null)
  const [newPhrase, setNewPhrase] = useState('')
  const [newAction, setNewAction] = useState('')
  const [newType, setNewType] = useState<'context' | 'salary' | 'gap' | 'routine'>('context')
  const [cName, setCName] = useState('')
  const [cPhone, setCPhone] = useState('')

  const loadAll = useCallback(async () => {
    try {
      const [t, m, r, g, ct, tl] = await Promise.all([
        api.trustMemory(),
        api.excusesMirror(),
        api.listTriggers(),
        api.gapsNow(),
        api.listContacts(),
        api.listCustomTools(),
      ])
      setTrust(t)
      setMirror(m)
      setRules(r.rules || [])
      setGap(g)
      setContacts(ct.contacts || [])
      setCustomTools(tl.tools || [])
    } catch {
      // keep calm if backend is waking
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll, refreshSignal])

  async function handleAddRule(e: React.FormEvent) {
    e.preventDefault()
    if (!newPhrase.trim() || !newAction.trim()) return
    await api.createTrigger({ trigger_phrase: newPhrase.trim(), action_text: newAction.trim(), trigger_type: newType })
    setNewPhrase('')
    setNewAction('')
    onNotify('Added If-Then trigger rule', 'emerald')
    loadAll()
  }

  async function handleFire(rule: IfThenRuleItem) {
    const res = await api.fireTrigger(rule.id)
    onNotify(`Triggered: ${res.action_text}`, 'emerald')
    window.open(res.whatsapp_url, '_blank', 'noopener,noreferrer')
    loadAll()
  }

  return (
    <div className="space-y-4">
      {/* Live Free-Gap Suggestion */}
      {gap?.in_gap_now && gap.suggestion && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50/80 px-4 py-3 text-xs text-emerald-950">
          <div>
            <span className="inline-flex items-center gap-1 font-bold text-emerald-800">
              <Zap className="h-3.5 w-3.5" /> Free {gap.free_minutes}m right now ({gap.gap_label})
            </span>
            <p className="mt-0.5 text-emerald-900">
              Best quick win: <b>{gap.suggestion.title}</b>
            </p>
          </div>
          {gap.suggestion.whatsapp_url && (
            <a
              href={gap.suggestion.whatsapp_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-3 py-1.5 font-semibold text-white hover:bg-emerald-700"
            >
              <MessageCircle className="h-3.5 w-3.5" /> Do it now
            </a>
          )}
        </div>
      )}

      {/* 1. Private Promise Score & Bilateral Trust Memory */}
      {trust && (
        <section className="space-y-3 rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#18181B]">
                <Shield className="h-4 w-4 text-emerald-600" /> Promise Score &amp; Trust Memory
              </h3>
              <p className="mt-0.5 text-[11px] text-[#71717A]">{trust.private_note}</p>
            </div>
            <div className="rounded-2xl bg-[#FAF9F6] px-3.5 py-2 text-center">
              <div className="text-lg font-extrabold tabular-nums text-[#18181B]">{trust.self_promise_score}%</div>
              <div className="text-[10px] font-medium text-[#71717A]">Your score</div>
            </div>
          </div>

          <p className="rounded-xl bg-[#FAF9F6] px-3 py-2 text-xs text-[#52525B]">{trust.self_tip}</p>

          {trust.counterparties.length > 0 && (
            <div className="space-y-2 pt-1">
              <p className="text-[10px] font-bold uppercase tracking-wider text-[#A1A1AA]">Reliability by person</p>
              {trust.counterparties.map((p) => (
                <div key={p.counterparty} className="space-y-1 rounded-xl border border-[#F0EDE8] p-3">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold text-[#18181B]">
                      {p.counterparty}{' '}
                      <span className="font-normal text-[#A1A1AA]">
                        ({p.completed}/{p.total} done{p.overdue > 0 ? ` · ${p.overdue} overdue` : ''})
                      </span>
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 font-mono text-[11px] font-bold ${
                        p.score >= 80
                          ? 'bg-emerald-50 text-emerald-700'
                          : p.score >= 55
                            ? 'bg-amber-50 text-amber-700'
                            : 'bg-rose-50 text-rose-700'
                      }`}
                    >
                      {p.score}%
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
                    <div
                      className={`h-full rounded-full ${
                        p.score >= 80 ? 'bg-emerald-500' : p.score >= 55 ? 'bg-amber-500' : 'bg-rose-500'
                      }`}
                      style={{ width: `${p.score}%` }}
                    />
                  </div>
                  <p className="text-[11px] text-[#71717A]">{p.buffer_tip}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* 2. The Excuses Mirror */}
      {mirror && (
        <section className="space-y-3 rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft">
          <div className="flex items-center justify-between">
            <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#18181B]">
              <Sparkles className="h-4 w-4 text-amber-500" /> Excuses Mirror
            </h3>
            <span className="rounded-full bg-[#FAF9F6] px-2.5 py-0.5 text-[11px] font-semibold text-[#52525B]">
              {mirror.total_excuses} logged
            </span>
          </div>
          <p className="rounded-xl bg-amber-50/70 px-3 py-2 text-xs leading-relaxed text-amber-950">{mirror.mirror_line}</p>
          {mirror.patterns.length > 0 && (
            <div className="space-y-2">
              {mirror.patterns.map((pat) => (
                <div key={pat.pattern} className="rounded-xl border border-[#F0EDE8] p-3 text-xs">
                  <div className="flex items-center justify-between font-semibold text-[#18181B]">
                    <span>{pat.label}</span>
                    <span className="rounded-full bg-rose-50 px-2 py-0.5 text-[10px] font-bold text-rose-600">{pat.count}×</span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#71717A]">{pat.counter_move}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {/* 3. If-Then Trigger Rules */}
      <section className="space-y-3 rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft">
        <div>
          <h3 className="text-sm font-bold text-[#18181B]">If-Then Triggers</h3>
          <p className="text-[11px] text-[#71717A]">Fire context promises when the moment hits — not just on rigid clocks.</p>
        </div>

        <form onSubmit={handleAddRule} className="grid grid-cols-1 gap-2 sm:grid-cols-12">
          <input
            value={newPhrase}
            onChange={(e) => setNewPhrase(e.target.value)}
            placeholder="If… (e.g. Ghar pahunchte hi)"
            className="rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs outline-none focus:border-[#18181B] sm:col-span-4"
          />
          <input
            value={newAction}
            onChange={(e) => setNewAction(e.target.value)}
            placeholder="Then… (e.g. Call Mummy)"
            className="rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs outline-none focus:border-[#18181B] sm:col-span-4"
          />
          <select
            value={newType}
            onChange={(e) => setNewType(e.target.value as typeof newType)}
            className="rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-2 py-2 text-xs outline-none sm:col-span-2"
          >
            <option value="context">Context</option>
            <option value="salary">Salary</option>
            <option value="gap">Free gap</option>
            <option value="routine">Routine</option>
          </select>
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-xl bg-[#18181B] px-3 py-2 text-xs font-semibold text-white hover:bg-zinc-800 sm:col-span-2"
          >
            <Plus className="h-3.5 w-3.5" /> Add
          </button>
        </form>

        <div className="space-y-2">
          {rules.length === 0 ? (
            <p className="text-xs text-[#A1A1AA]">No trigger rules yet.</p>
          ) : (
            rules.map((r) => (
              <div key={r.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#F0EDE8] px-3 py-2.5 text-xs">
                <div className="flex min-w-0 flex-1 items-center gap-1.5">
                  <span className="truncate font-semibold text-[#18181B]">{r.trigger_phrase}</span>
                  <ArrowRight className="h-3 w-3 shrink-0 text-[#A1A1AA]" />
                  <span className="truncate text-[#52525B]">{r.action_text}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleFire(r)}
                    className="inline-flex items-center gap-1 rounded-full bg-emerald-600 px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-emerald-700"
                  >
                    <Play className="h-3 w-3" /> Fire
                  </button>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteTrigger(r.id)
                      loadAll()
                    }}
                    className="rounded-full p-1 text-[#A1A1AA] hover:bg-rose-50 hover:text-rose-600"
                    title="Delete rule"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </section>

      {/* 4. Personal Assistant Contacts (for "Call Mamma", "WhatsApp Rohan") */}
      <section className="space-y-3 rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft">
        <div>
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#18181B]">
            <UserPlus className="h-4 w-4 text-emerald-600" /> Contacts (1-Tap Call &amp; WhatsApp)
          </h3>
          <p className="text-[11px] text-[#71717A]">
            Save once — “Call Mamma”, “Call Mumma”, or “मम्मी को कॉल करो” all resolve automatically.
          </p>
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault()
            if (!cName.trim() || !cPhone.trim()) return
            await api.saveContact({ name: cName.trim(), phone: cPhone.trim() })
            setCName('')
            setCPhone('')
            onNotify('Saved contact!', 'emerald')
            loadAll()
          }}
          className="grid grid-cols-1 gap-2 sm:grid-cols-12"
        >
          <input
            value={cName}
            onChange={(e) => setCName(e.target.value)}
            placeholder="Name (e.g. Mamma, Rohan)"
            className="rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs outline-none focus:border-[#18181B] sm:col-span-5"
          />
          <input
            type="tel"
            value={cPhone}
            onChange={(e) => setCPhone(e.target.value)}
            placeholder="Phone (+919876543210)"
            className="rounded-xl border border-[#EAE7E1] bg-[#FAF9F6] px-3 py-2 text-xs outline-none focus:border-[#18181B] sm:col-span-5"
          />
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1 rounded-xl bg-emerald-600 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-700 sm:col-span-2"
          >
            <Plus className="h-3.5 w-3.5" /> Save
          </button>
        </form>

        <div className="space-y-1.5">
          {contacts.length === 0 ? (
            <p className="text-xs text-[#A1A1AA]">No contacts saved yet — add Mamma or Papa to dial by voice!</p>
          ) : (
            contacts.map((ct) => (
              <div key={ct.id} className="flex items-center justify-between gap-2 rounded-xl border border-[#F0EDE8] px-3 py-2 text-xs">
                <div className="min-w-0">
                  <span className="font-semibold text-[#18181B]">{ct.name}</span>
                  <span className="ml-2 font-mono text-[11px] text-[#71717A]">{ct.phone}</span>
                </div>
                <div className="flex items-center gap-1.5">
                  {ct.phone && (
                    <a
                      href={`tel:${ct.phone}`}
                      className="inline-flex items-center gap-1 rounded-full bg-[#18181B] px-2.5 py-1 text-[10px] font-semibold text-white hover:bg-zinc-800"
                    >
                      <Phone className="h-3 w-3" /> Call
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteContact(ct.id)
                      loadAll()
                    }}
                    className="rounded-full p-1 text-[#A1A1AA] hover:bg-rose-50 hover:text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </section>

      {/* 5. Agent Tool Forge (self-authored sandboxed tools created by Pakka Brain) */}
      <section className="space-y-3 rounded-3xl border border-[#EAE7E1] bg-white p-5 shadow-soft">
        <div>
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-[#18181B]">
            <Wrench className="h-4 w-4 text-emerald-600" /> Agent Tool Forge
          </h3>
          <p className="text-[11px] text-[#71717A]">
            When Pakka needs a new capability (bill splitter, EMI/GST calc, custom launcher), it safely writes and reuses AST-sandboxed tools here.
          </p>
        </div>

        <div className="space-y-2">
          {customTools.length === 0 ? (
            <p className="text-xs text-[#A1A1AA]">
              No custom tools forged yet — ask Pakka something like “Split a ₹2450 dinner with 10% tip between 4 friends” and watch it build one!
            </p>
          ) : (
            customTools.map((tl) => (
              <div key={tl.id} className="rounded-xl border border-[#F0EDE8] bg-[#FAF9F6]/60 p-3 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono font-bold text-[#18181B]">{tl.name}</span>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#52525B] ring-1 ring-[#EAE7E1]">
                        {tl.tool_kind === 'url_template' ? 'URL launcher' : 'Python sandbox'}
                      </span>
                      <span className="text-[10px] font-medium text-emerald-700">
                        used {tl.usage_count}×
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#52525B]">{tl.description}</p>
                  </div>
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deleteCustomTool(tl.id)
                      onNotify(`Removed tool ${tl.name}`, 'neutral')
                      loadAll()
                    }}
                    className="rounded-full p-1 text-[#A1A1AA] hover:bg-rose-50 hover:text-rose-600"
                    title="Delete custom tool"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                {tl.code && (
                  <details className="mt-2">
                    <summary className="cursor-pointer select-none text-[10px] font-semibold text-[#71717A] hover:text-[#18181B]">
                      View sandboxed code
                    </summary>
                    <pre className="mt-1 max-h-40 overflow-x-auto rounded-lg bg-[#18181B] p-2.5 font-mono text-[10px] text-emerald-200">
                      {tl.code}
                    </pre>
                  </details>
                )}
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  )
}
