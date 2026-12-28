import { Check, CheckCircle2, Copy, Download, MessageCircle, ShieldCheck, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import type { Commitment, PactCardData } from '../types'

interface ModalProps {
  commitment: Commitment
  onClose: () => void
  onNotify: (msg: string, tone?: 'emerald' | 'amber' | 'coral' | 'neutral') => void
}

function downloadPactPng(pact: PactCardData) {
  const canvas = document.createElement('canvas')
  canvas.width = 960
  canvas.height = 540
  const ctx = canvas.getContext('2d')
  if (!ctx) return

  // Clean cream card background with dark border accent
  ctx.fillStyle = '#FAF9F6'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.fillStyle = '#18181B'
  ctx.fillRect(0, 0, canvas.width, 16)

  ctx.fillStyle = '#FFFFFF'
  ctx.strokeStyle = '#E5E7EB'
  ctx.lineWidth = 3
  ctx.beginPath()
  ctx.roundRect(48, 56, 864, 428, 28)
  ctx.fill()
  ctx.stroke()

  ctx.fillStyle = '#059669'
  ctx.font = 'bold 24px "Plus Jakarta Sans", sans-serif'
  ctx.fillText('PAKKA PACT  •  LIVE PROMISE CARD', 96, 122)

  ctx.fillStyle = '#18181B'
  ctx.font = 'bold 46px "Plus Jakarta Sans", sans-serif'
  const title = pact.title.length > 34 ? `${pact.title.slice(0, 34)}…` : pact.title
  ctx.fillText(title, 96, 215)

  ctx.fillStyle = '#52525B'
  ctx.font = '26px "Plus Jakarta Sans", sans-serif'
  ctx.fillText(`Due: ${pact.due_label || pact.due_iso || 'Today'}`, 96, 280)
  ctx.fillText(`With: ${pact.counterparty}   •   Code: ${pact.pact_code}`, 96, 326)

  ctx.fillStyle = pact.status === 'completed' ? '#059669' : '#18181B'
  ctx.beginPath()
  ctx.roundRect(96, 378, 260, 56, 28)
  ctx.fill()
  ctx.fillStyle = '#FFFFFF'
  ctx.font = 'bold 24px "Plus Jakarta Sans", sans-serif'
  ctx.fillText(pact.status === 'completed' ? 'VERIFIED DONE' : 'LOCKED & ACTIVE', 128, 415)

  ctx.fillStyle = '#71717A'
  ctx.font = '20px "JetBrains Mono", monospace'
  ctx.fillText('pakka-indol.vercel.app', 625, 415)

  const url = canvas.toDataURL('image/png')
  const a = document.createElement('a')
  a.href = url
  a.download = `pakka-pact-${pact.pact_code}.png`
  a.click()
}

export function PactModal({ commitment, onClose, onNotify }: ModalProps) {
  const [pact, setPact] = useState<PactCardData | null>(null)
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    api
      .createPact(commitment.id)
      .then(setPact)
      .catch((err) => onNotify(`Could not create pact: ${err.message}`, 'coral'))
  }, [commitment.id, onNotify])

  function handleCopy() {
    if (!pact?.share_url) return
    navigator.clipboard?.writeText(pact.share_url).catch(() => {})
    setCopied(true)
    onNotify('Copied shareable Pact link!', 'emerald')
    window.setTimeout(() => setCopied(false), 1800)
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-0 backdrop-blur-sm sm:items-center sm:p-4">
      <div className="animate-sheet-up w-full max-w-md overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl">
        <div className="flex items-center justify-between border-b border-[#F0EDE8] bg-[#FAF9F6] px-5 py-4">
          <div className="flex items-center gap-2 text-sm font-bold text-[#18181B]">
            <ShieldCheck className="h-4 w-4 text-emerald-600" /> Shareable Pakka Pact
          </div>
          <button onClick={onClose} className="rounded-full p-1 text-[#A1A1AA] hover:bg-zinc-200 hover:text-[#18181B]">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-4 p-5">
          {!pact ? (
            <p className="py-6 text-center text-xs text-[#71717A]">Generating your Pact card…</p>
          ) : (
            <>
              <div className="rounded-2xl border-2 border-[#18181B] bg-[#FAF9F6] p-5 shadow-sm">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-bold uppercase tracking-widest text-emerald-700">
                    Pakka Pact
                  </span>
                  <span className="rounded-full bg-white px-2.5 py-0.5 font-mono text-[10px] font-bold text-[#18181B] ring-1 ring-[#EAE7E1]">
                    #{pact.pact_code}
                  </span>
                </div>
                <h3 className="mt-3 text-lg font-extrabold leading-snug text-[#18181B]">{pact.title}</h3>
                <p className="mt-1.5 text-xs text-[#52525B]">
                  Due: <b>{pact.due_label}</b>
                </p>
                <p className="text-xs text-[#52525B]">With: {pact.counterparty}</p>
                <div className="mt-4 flex items-center gap-2">
                  <span
                    className={`rounded-full px-3 py-1 text-[10px] font-bold text-white ${
                      pact.status === 'completed' ? 'bg-emerald-600' : 'bg-[#18181B]'
                    }`}
                  >
                    {pact.status === 'completed' ? 'VERIFIED DONE' : 'LOCKED & ACTIVE'}
                  </span>
                  {pact.streak_count > 0 && (
                    <span className="rounded-full bg-amber-100 px-2.5 py-1 text-[10px] font-bold text-amber-900">
                      🔥 {pact.streak_count}d streak
                    </span>
                  )}
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                {pact.whatsapp_url && (
                  <a
                    href={pact.whatsapp_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    <MessageCircle className="h-3.5 w-3.5" /> WhatsApp
                  </a>
                )}
                <button
                  type="button"
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#EAE7E1] bg-white px-4 py-2 text-xs font-semibold text-[#18181B] hover:bg-zinc-50"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-emerald-600" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied' : 'Copy Link'}
                </button>
                <button
                  type="button"
                  onClick={() => downloadPactPng(pact)}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-800"
                >
                  <Download className="h-3.5 w-3.5" /> PNG Card
                </button>
              </div>
              <p className="text-[10px] leading-relaxed text-[#71717A]">
                Read-only public card — viewers only see this one promise, never your private notes, schedule, or recordings.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

export function PublicPactView({ code }: { code: string }) {
  const [pact, setPact] = useState<PactCardData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .getPublicPact(code)
      .then(setPact)
      .catch(() => setError('This Pakka Pact link was not found or has been cleared.'))
  }, [code])

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#FAF9F6] p-6">
      <div className="w-full max-w-md rounded-3xl border-2 border-[#18181B] bg-white p-7 shadow-soft">
        <div className="flex items-center justify-between">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-700">
            <ShieldCheck className="h-4 w-4" /> Verified Pakka Pact
          </span>
          <span className="font-mono text-xs font-bold text-[#71717A]">#{code.toUpperCase()}</span>
        </div>

        {error ? (
          <p className="mt-5 text-sm text-[#71717A]">{error}</p>
        ) : !pact ? (
          <p className="mt-5 text-sm text-[#71717A]">Loading live promise status…</p>
        ) : (
          <div className="mt-5 space-y-3">
            <h1 className="text-2xl font-extrabold tracking-tight text-[#18181B]">{pact.title}</h1>
            <p className="text-sm text-[#52525B]">With: <b>{pact.counterparty}</b></p>
            {pact.due_iso && (
              <p className="text-sm text-[#52525B]">
                Due: <b>{new Date(pact.due_iso).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })} IST</b>
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2 pt-2">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-bold text-white ${
                  pact.status === 'completed' ? 'bg-emerald-600' : 'bg-[#18181B]'
                }`}
              >
                {pact.status === 'completed' && <CheckCircle2 className="h-3.5 w-3.5" />}
                {pact.status === 'completed' ? 'Completed' : 'Locked & In Progress'}
              </span>
              {pact.proof_verified && (
                <span className="rounded-full bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-800 ring-1 ring-emerald-200">
                  Proof Verified
                </span>
              )}
              {pact.streak_count > 0 && (
                <span className="rounded-full bg-amber-100 px-3 py-1.5 text-xs font-bold text-amber-900">
                  🔥 {pact.streak_count}d streak
                </span>
              )}
            </div>
            {(pact.subtasks_total || 0) > 0 && (
              <p className="pt-1 text-xs text-[#71717A]">
                Micro-steps completed: <b>{pact.subtasks_done}/{pact.subtasks_total}</b>
              </p>
            )}
          </div>
        )}

        <a
          href="/"
          className="mt-6 inline-flex w-full items-center justify-center rounded-full border border-[#EAE7E1] bg-[#FAF9F6] py-2.5 text-xs font-semibold text-[#18181B] hover:bg-zinc-100"
        >
          Open Pakka
        </a>
      </div>
    </div>
  )
}
