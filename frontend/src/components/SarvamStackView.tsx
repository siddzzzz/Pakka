import { RefreshCw } from 'lucide-react'
import type { TelemetrySummary } from '../types'

interface Props {
  telemetry: TelemetrySummary | null
  onRefresh: () => void
}

export function SarvamStackView({ telemetry, onRefresh }: Props) {
  return (
    <div className="mx-auto flex h-full min-h-0 w-full max-w-[1440px] flex-col overflow-y-auto bg-black p-5 space-y-6">
      {/* Header Row */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#262626] pb-4">
        <div>
          <h2 className="font-mono text-sm font-bold uppercase tracking-[0.14em] text-white">
            Sarvam AI Stack · All 11 Products
          </h2>
          <p className="mt-1 text-xs text-[#737373]">
            Live call counts and average latencies captured directly from the official Python SDKs.
          </p>
        </div>
        <button
          onClick={onRefresh}
          className="flex items-center gap-1.5 border border-[#262626] bg-[#111111] px-3 py-1.5 font-mono text-[11px] uppercase tracking-wider text-white hover:border-white"
        >
          <RefreshCw className="h-3 w-3" /> Refresh
        </button>
      </div>

      {!telemetry ? (
        <div className="py-16 text-center font-mono text-xs text-[#737373]">Loading Sarvam telemetry…</div>
      ) : (
        <>
          {/* Summary Strip */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="border border-[#262626] bg-[#0C0C0C] p-4">
              <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">Products Active Live</div>
              <div className="mt-1 font-mono text-3xl font-bold tabular-nums text-[#10B981]">
                {telemetry.active_products}
                <span className="text-base text-[#525252]"> / {telemetry.total_products}</span>
              </div>
            </div>
            <div className="border border-[#262626] bg-[#0C0C0C] p-4">
              <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">Total SDK Calls</div>
              <div className="mt-1 font-mono text-3xl font-bold tabular-nums text-white">{telemetry.total_calls}</div>
            </div>
            <div className="border border-[#262626] bg-[#0C0C0C] p-4">
              <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">Indian Languages Wired</div>
              <div className="mt-1 font-mono text-3xl font-bold tabular-nums text-white">
                10<span className="text-base text-[#525252]"> + EN</span>
              </div>
            </div>
          </div>

          {/* 11-Product Grid */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {telemetry.products.map((p) => {
              const live = p.calls > 0
              return (
                <div
                  key={p.id}
                  className={`border p-4 ${live ? 'border-[#10B981]/50 bg-[#0E0E0E]' : 'border-[#262626] bg-[#0A0A0A]'}`}
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 rounded-full ${
                          p.last_status === 'ok'
                            ? 'bg-[#10B981]'
                            : p.last_status === 'fallback'
                              ? 'bg-[#F59E0B]'
                              : p.last_status === 'error'
                                ? 'bg-[#EF4444]'
                                : 'bg-[#525252]'
                        }`}
                      />
                      <span className="text-sm font-bold text-white">{p.name}</span>
                      <span className="border border-[#262626] px-1.5 py-0.5 font-mono text-[9px] uppercase text-[#737373]">
                        {p.layer}
                      </span>
                    </div>
                    <span
                      className={`font-mono text-[10px] uppercase tabular-nums ${
                        live ? 'text-[#10B981]' : 'text-[#525252]'
                      }`}
                    >
                      {live ? `LIVE · ${p.calls}× · ${p.avg_latency_ms}ms` : 'WIRED · READY'}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-[#A3A3A3]">{p.role}</p>
                  <p className="mt-2 font-mono text-[10px] text-[#525252]">{p.file}</p>
                </div>
              )
            })}
          </div>

          {/* Recent SDK Trace */}
          {telemetry.recent_events.length > 0 && (
            <div className="space-y-2">
              <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">
                Recent SDK Call Trace
              </div>
              <div className="divide-y divide-[#1A1A1A] border border-[#262626] bg-[#080808]">
                {telemetry.recent_events.slice(0, 15).map((ev) => (
                  <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 font-mono text-[11px]">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="tabular-nums text-[#525252]">{ev.timestamp_ist.slice(11, 19)}</span>
                      <span className="font-semibold text-white">{ev.product}</span>
                      <span className="text-[#525252]">/</span>
                      <span className="truncate text-[#A3A3A3]">{ev.operation}</span>
                    </div>
                    <div className="flex items-center gap-3 tabular-nums">
                      <span
                        className={
                          ev.status === 'ok'
                            ? 'text-[#10B981]'
                            : ev.status === 'fallback'
                              ? 'text-[#F59E0B]'
                              : 'text-[#EF4444]'
                        }
                      >
                        {ev.status.toUpperCase()}
                      </span>
                      <span className="text-[#737373]">{ev.latency_ms}ms</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  )
}
