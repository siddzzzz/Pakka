import { ChevronDown, StickyNote, Trash2 } from 'lucide-react'
import { useState } from 'react'
import type { NoteItem } from '../types'

interface Props {
  notes: NoteItem[]
  onDelete: (id: string) => void
}

export function SavedNotes({ notes, onDelete }: Props) {
  const [open, setOpen] = useState(true)

  if (notes.length === 0) return null

  return (
    <section className="overflow-hidden rounded-2xl border border-[#EAE7E1] bg-white shadow-sm">
      <button
        onClick={() => setOpen((v) => !v)}
        className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition hover:bg-[#FAF9F6]"
      >
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-amber-50 text-amber-600">
            <StickyNote className="h-4 w-4" />
          </div>
          <div>
            <div className="text-xs font-semibold text-[#18181B]">Saved Notes ({notes.length})</div>
            <div className="text-[11px] text-[#71717A]">Important non-schedule details Pakka remembered</div>
          </div>
        </div>
        <ChevronDown
          className={`h-4 w-4 shrink-0 text-[#A1A1AA] transition-transform duration-200 ${open ? 'rotate-180' : ''}`}
        />
      </button>

      {open && (
        <div className="space-y-2 border-t border-[#F0EDE8] bg-[#FAF9F6]/60 p-3">
          {notes.map((n) => (
            <div
              key={n.id}
              className="animate-slide-up flex items-start justify-between gap-2 rounded-xl border border-[#EAE7E1] bg-white p-3"
            >
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-1.5">
                  <span className="truncate text-xs font-bold text-[#18181B]">{n.title}</span>
                  <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[9px] font-semibold uppercase text-amber-700">
                    {n.category}
                  </span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-[#52525B]">{n.content}</p>
              </div>
              <button
                onClick={() => onDelete(n.id)}
                className="shrink-0 rounded-full p-1 text-[#A1A1AA] hover:bg-rose-50 hover:text-rose-600"
                title="Delete note"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
