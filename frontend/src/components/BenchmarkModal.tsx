import { Sparkles, X } from 'lucide-react'
import type { BenchmarkResult } from '../types'

interface Props {
  result: BenchmarkResult | null
  loading: boolean
  onClose: () => void
}

export function BenchmarkModal({ result, loading, onClose }: Props) {
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4">
      <div className="animate-sheet-up w-full max-w-lg overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl">
        <div className="flex items-center justify-between border-b border-[#F0EDE8] px-5 py-4">
          <div className="flex items-center gap-2 text-sm font-bold text-[#18181B]">
            <Sparkles className="h-4 w-4 text-emerald-600" />
            <span>Second Opinion Check</span>
          </div>
          <button onClick={onClose} className="rounded-full p-1 text-[#A1A1AA] hover:bg-zinc-100 hover:text-[#18181B]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 p-5">
          {loading ? (
            <div className="py-10 text-center text-xs font-medium text-[#71717A]">
              Asking Qwen, Gemma &amp; DeepSeek to double-check…
            </div>
          ) : !result ? (
            <div className="py-8 text-center text-xs text-[#A1A1AA]">No results yet.</div>
          ) : (
            <>
              {result.commitment_title && (
                <div className="rounded-2xl bg-[#FAF9F6] p-3.5">
                  <div className="text-sm font-bold text-[#18181B]">{result.commitment_title}</div>
                  {result.agreement && (
                    <div className="mt-1 text-xs font-semibold text-emerald-700">{result.agreement}</div>
                  )}
                </div>
              )}

              <div className="space-y-2">
                {result.models.map((m) => (
                  <div key={m.model} className="rounded-2xl border border-[#EAE7E1] bg-white p-3.5">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="font-bold text-[#18181B]">{m.model}</span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[10px] font-semibold tabular-nums ${
                          m.classification === 'hard'
                            ? 'bg-emerald-50 text-emerald-700'
                            : m.classification === 'soft'
                              ? 'bg-amber-50 text-amber-700'
                              : 'bg-zinc-100 text-zinc-500'
                        }`}
                      >
                        {m.classification.toUpperCase()} · {Math.round(m.confidence * 100)}%
                      </span>
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-[#71717A]">{m.rationale}</p>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
