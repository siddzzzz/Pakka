import { Cpu, X } from 'lucide-react'
import type { BenchmarkResult } from '../types'

interface Props {
  result: BenchmarkResult | null
  loading: boolean
  onClose: () => void
}

export function BenchmarkModal({ result, loading, onClose }: Props) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 p-4">
      <div className="w-full max-w-2xl border border-[#262626] bg-[#0A0A0A]">
        <div className="flex items-center justify-between border-b border-[#262626] px-4 py-3">
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.14em] text-white">
            <Cpu className="h-4 w-4 text-[#10B981]" />
            <span>Token Factory Multi-Model Verification</span>
          </div>
          <button onClick={onClose} className="text-[#737373] hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          {loading ? (
            <div className="py-10 text-center font-mono text-xs uppercase tracking-widest text-[#737373]">
              Querying Qwen / Gemma / DeepSeek via Sarvam Token Factory…
            </div>
          ) : !result ? (
            <div className="py-8 text-center font-mono text-xs text-[#737373]">No verification data yet.</div>
          ) : (
            <>
              {result.commitment_title && (
                <div className="border border-[#262626] bg-[#111111] p-3">
                  <div className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">Audited Commitment</div>
                  <div className="mt-1 text-sm font-semibold text-white">{result.commitment_title}</div>
                  {result.agreement && (
                    <div className="mt-1.5 font-mono text-[10px] uppercase tracking-wider text-[#10B981]">
                      CONSENSUS: {result.agreement}
                    </div>
                  )}
                </div>
              )}

              <div className="space-y-2">
                {result.models.map((m) => (
                  <div key={m.model} className="border border-[#262626] bg-black p-3">
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-white">{m.model}</span>
                        <span className="border border-[#262626] px-1.5 py-0.5 text-[9px] uppercase text-[#737373]">
                          {m.provider}
                        </span>
                      </div>
                      <div className="flex items-center gap-3 tabular-nums">
                        <span
                          className={
                            m.classification === 'hard'
                              ? 'text-[#10B981]'
                              : m.classification === 'soft'
                                ? 'text-[#F59E0B]'
                                : 'text-[#737373]'
                          }
                        >
                          {m.classification.toUpperCase()} ({Math.round(m.confidence * 100)}%)
                        </span>
                        <span className="text-[#525252]">{m.latency_ms}ms</span>
                      </div>
                    </div>
                    <p className="mt-1.5 text-xs text-[#A3A3A3]">{m.rationale}</p>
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
