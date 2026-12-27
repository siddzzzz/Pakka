import { CheckCircle2, Lock, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api'
import type { MorningTriageResponse } from '../types'

interface Props {
  triage: MorningTriageResponse
  onClose: () => void
  onApplied: (msg: string) => void
}

export function MorningTriageModal({ triage, onClose, onApplied }: Props) {
  const [selected, setSelected] = useState<string[]>(triage.suggested_keep_ids.slice(0, triage.cap))
  const [overflowMode, setOverflowMode] = useState<'tomorrow' | 'parking_lot'>('tomorrow')
  const [saving, setSaving] = useState(false)

  const protectedSet = new Set(triage.protected_ids)

  function toggle(id: string) {
    if (protectedSet.has(id)) return
    setSelected((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id)
      if (prev.length >= triage.cap) return prev
      return [...prev, id]
    })
  }

  async function handleApply() {
    setSaving(true)
    try {
      const res = await api.applyMorningTriage(selected, overflowMode)
      onApplied(
        `Locked your top ${res.kept_count} for today — moved ${res.moved_count} to ${
          overflowMode === 'tomorrow' ? 'Tomorrow 10 AM' : 'Maybe'
        }`,
      )
      onClose()
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4">
      <div className="animate-sheet-up w-full max-w-lg overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl">
        <div className="flex items-center justify-between border-b border-[#F0EDE8] bg-[#FAF9F6] px-5 py-4">
          <div>
            <h2 className="text-base font-bold text-[#18181B]">Pick Your 3 Promises Today</h2>
            <p className="text-xs text-[#71717A]">
              You have {triage.today_count} lined up — carrying max {triage.cap} beats snoozing all of them.
            </p>
          </div>
          <button onClick={onClose} className="rounded-full p-1.5 text-[#A1A1AA] hover:bg-zinc-200 hover:text-[#18181B]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[55vh] space-y-2 overflow-y-auto p-5">
          {triage.items.map((item) => {
            const isProt = protectedSet.has(item.id)
            const checked = isProt || selected.includes(item.id)
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => toggle(item.id)}
                className={`flex w-full items-center justify-between gap-3 rounded-2xl border p-3.5 text-left transition ${
                  checked
                    ? 'border-emerald-300 bg-emerald-50/70'
                    : 'border-[#EAE7E1] bg-white hover:border-zinc-300'
                }`}
              >
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-[#18181B]">{item.title}</p>
                  <p className="mt-0.5 text-[11px] text-[#71717A]">
                    {isProt ? 'Protected lock — stays today' : item.counterparty || 'Self'}
                  </p>
                </div>
                {isProt ? (
                  <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-zinc-900 px-2 py-0.5 text-[10px] font-semibold text-white">
                    <Lock className="h-3 w-3" /> Locked
                  </span>
                ) : (
                  <CheckCircle2
                    className={`h-5 w-5 shrink-0 ${checked ? 'text-emerald-600' : 'text-zinc-300'}`}
                  />
                )}
              </button>
            )
          })}
        </div>

        <div className="space-y-3 border-t border-[#F0EDE8] bg-[#FAF9F6] px-5 py-4">
          <div className="flex items-center justify-between gap-2 text-xs">
            <span className="font-medium text-[#52525B]">Move the rest to:</span>
            <div className="flex gap-1.5">
              <button
                type="button"
                onClick={() => setOverflowMode('tomorrow')}
                className={`rounded-full px-3 py-1 font-semibold transition ${
                  overflowMode === 'tomorrow' ? 'bg-[#18181B] text-white' : 'border border-[#EAE7E1] bg-white text-[#52525B]'
                }`}
              >
                Tomorrow 10 AM
              </button>
              <button
                type="button"
                onClick={() => setOverflowMode('parking_lot')}
                className={`rounded-full px-3 py-1 font-semibold transition ${
                  overflowMode === 'parking_lot' ? 'bg-[#18181B] text-white' : 'border border-[#EAE7E1] bg-white text-[#52525B]'
                }`}
              >
                Maybe
              </button>
            </div>
          </div>

          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#52525B]">
              {selected.length} / {triage.cap} selected
            </span>
            <button
              type="button"
              disabled={saving || selected.length === 0}
              onClick={handleApply}
              className="rounded-full bg-emerald-600 px-5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-40"
            >
              {saving ? 'Applying…' : 'Lock My Day'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
