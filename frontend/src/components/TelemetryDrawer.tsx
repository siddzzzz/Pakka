import { Activity, X } from 'lucide-react'
import type { TelemetrySummary } from '../types'

interface Props {
  telemetry: TelemetrySummary | null
  onClose: () => void
  onRefresh: () => void
}

export function TelemetryDrawer({ telemetry, onClose, onRefresh }: Props) {
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/70">
      <div className="flex h-full w-full max-w-md flex-col border-l border-[#262626] bg-[#080808]">
        <div className="flex items-center justify-between border-b border-[#262626] px-4 py-3">
          <div className="flex items-center gap-2 font-mono text-xs font-semibold uppercase tracking-[0.14em] text-white">
            <Activity className="h-4 w-4 text-[#10B981]" />
            <span>Sarvam Stack Telemetry</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={onRefresh}
              className="border border-[#262626] px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-[#A3A3A3] hover:border-white hover:text-white"
            >
              Refresh
            </button>
            <button onClick={onClose} className="text-[#737373] hover:text-white">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {!telemetry ? (
          <div className="p-6 font-mono text-xs text-[#737373]">Loading telemetry…</div>
        ) : (
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            <div className="grid grid-cols-2 gap-2">
              <div className="border border-[#262626] bg-[#111111] p-3">
                <div className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">Active Products</div>
                <div className="mt-1 font-mono text-xl font-bold tabular-nums text-[#10B981]">
                  {telemetry.active_products}/{telemetry.total_products}
                </div>
              </div>
              <div className="border border-[#262626] bg-[#111111] p-3">
                <div className="font-mono text-[10px] uppercase tracking-wider text-[#737373]">Total SDK Calls</div>
                <div className="mt-1 font-mono text-xl font-bold tabular-nums text-white">{telemetry.total_calls}</div>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">
                All 11 Sarvam Products
              </div>
              {telemetry.products.map((p) => {
                const live = p.calls > 0
                return (
                  <div key={p.id} className="border border-[#262626] bg-[#111111] p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${
                            p.last_status === 'ok'
                              ? 'bg-[#10B981]'
                              : p.last_status === 'degraded' || p.last_status === 'fallback'
                                ? 'bg-[#F59E0B]'
                                : p.last_status === 'error'
                                  ? 'bg-[#EF4444]'
                                  : 'bg-[#525252]'
                          }`}
                        />
                        <span className="text-xs font-semibold text-white">{p.name}</span>
                        <span className="border border-[#262626] px-1 font-mono text-[9px] uppercase text-[#737373]">
                          {p.layer}
                        </span>
                      </div>
                      <span className="font-mono text-[10px] tabular-nums text-[#A3A3A3]">
                        {live ? `${p.calls}× · ${p.avg_latency_ms}ms` : 'STANDBY'}
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#737373]">{p.role}</p>
                    <p className="mt-1 font-mono text-[10px] text-[#525252]">{p.file}</p>
                  </div>
                )
              })}
            </div>

            {telemetry.recent_events.length > 0 && (
              <div className="space-y-1.5">
                <div className="font-mono text-[10px] uppercase tracking-widest text-[#737373]">Recent Calls</div>
                {telemetry.recent_events.slice(0, 12).map((ev) => (
                  <div
                    key={ev.id}
                    className="flex items-center justify-between border border-[#1F1F1F] bg-black px-2.5 py-1.5 font-mono text-[10px]"
                  >
                    <div className="min-w-0 truncate">
                      <span className="text-white">{ev.product}</span>
                      <span className="mx-1.5 text-[#525252]">/</span>
                      <span className="text-[#737373]">{ev.operation}</span>
                    </div>
                    <div className="ml-2 flex shrink-0 items-center gap-2 tabular-nums">
                      <span
                        className={
                          ev.status === 'ok'
                            ? 'text-[#10B981]'
                            : ev.status === 'degraded' || ev.status === 'fallback'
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
            )}
          </div>
        )}
      </div>
    </div>
  )
}
