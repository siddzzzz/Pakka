import type { LedgerResponse, NoteItem } from '../types'

function istIso(dayOffset: number, hour: number, minute: number): string {
  const now = new Date()
  const istNow = new Date(now.getTime() + (now.getTimezoneOffset() + 330) * 60000)
  istNow.setDate(istNow.getDate() + dayOffset)
  const y = istNow.getFullYear()
  const m = String(istNow.getMonth() + 1).padStart(2, '0')
  const d = String(istNow.getDate()).padStart(2, '0')
  const hh = String(hour).padStart(2, '0')
  const mm = String(minute).padStart(2, '0')
  return `${y}-${m}-${d}T${hh}:${mm}:00+05:30`
}

export function buildOfflinePreviewState(): { ledger: LedgerResponse; notes: NoteItem[] } {
  const nowIso = istIso(0, 10, 0)
  const billDue = istIso(1, 10, 0)
  const dentistDue = istIso(1, 10, 15)
  const deckDue = istIso(0, 18, 0)
  const receiptDue = istIso(1, 10, 0)

  const ledger: LedgerResponse = {
    outbound: [
      {
        id: 'prev_bill',
        utterance_id: 'prev_u1',
        title: 'Pay BESCOM electricity bill (₹2,450)',
        direction: 'outbound',
        counterparty: 'BESCOM',
        due_iso: billDue,
        status: 'scheduled',
        sincerity_prob: 0.94,
        deferral_count: 0,
        deferral_risk_prob: 0.08,
        collision_with_id: 'prev_dentist',
        cowork_draft_text: 'Reminder: Pay BESCOM electricity bill ₹2,450 before 10:00 AM IST.',
        reminder_sent: false,
        created_at: nowIso,
      },
      {
        id: 'prev_dentist',
        utterance_id: 'prev_u2',
        title: 'Dentist appointment at Indiranagar',
        direction: 'outbound',
        counterparty: 'Dr. Mehta',
        due_iso: dentistDue,
        status: 'scheduled',
        sincerity_prob: 0.91,
        deferral_count: 0,
        deferral_risk_prob: 0.05,
        collision_with_id: 'prev_bill',
        cowork_draft_text: 'Hi Dr. Mehta, confirming my 10:15 AM appointment tomorrow.',
        reminder_sent: false,
        created_at: nowIso,
      },
      {
        id: 'prev_deck',
        utterance_id: 'prev_u3',
        title: 'Send investor pitch deck to Rohan',
        direction: 'outbound',
        counterparty: 'Rohan',
        due_iso: deckDue,
        status: 'scheduled',
        sincerity_prob: 0.95,
        deferral_count: 0,
        deferral_risk_prob: 0.12,
        collision_with_id: null,
        cowork_draft_text: 'Hey Rohan, sending the updated pitch deck ahead of 6 PM IST as promised.',
        reminder_sent: false,
        created_at: nowIso,
      },
    ],
    inbound: [
      {
        id: 'prev_receipt',
        utterance_id: 'prev_u4',
        title: 'Revised hostel rent receipt from Priya',
        direction: 'inbound',
        counterparty: 'Priya',
        due_iso: receiptDue,
        status: 'scheduled',
        sincerity_prob: 0.92,
        deferral_count: 0,
        deferral_risk_prob: 0.04,
        collision_with_id: null,
        cowork_draft_text: 'Hi Priya, gentle nudge for the revised hostel rent receipt when free.',
        reminder_sent: false,
        created_at: nowIso,
      },
    ],
    soft_maybe: [
      {
        id: 'prev_maybe',
        utterance_id: 'prev_u5',
        title: 'Organize weekend hackathon slides',
        direction: 'outbound',
        counterparty: 'Self',
        due_iso: null,
        status: 'soft_maybe',
        sincerity_prob: 0.61,
        deferral_count: 0,
        deferral_risk_prob: 0.25,
        collision_with_id: null,
        cowork_draft_text: null,
        reminder_sent: false,
        created_at: nowIso,
      },
    ],
    completed: [],
    recent_utterances: [
      {
        id: 'prev_u1',
        timestamp_ist: nowIso,
        source_type: 'offline_preview',
        stt_engine: 'saaras',
        detected_lang: 'hi-IN',
        transcript_text: 'Kal subah 10 baje electricity bill bharna hai aur 10:15 pe dentist jana hai.',
        audio_purged: true,
        classification: 'hard',
        prism_scores: { hard: 0.94, soft: 0.04, filler: 0.02 },
      },
      {
        id: 'prev_u6',
        timestamp_ist: nowIso,
        source_type: 'offline_preview',
        stt_engine: 'dictate',
        detected_lang: 'hi-IN',
        transcript_text: 'Haan yaar pakka milte hain jaldi!',
        audio_purged: true,
        classification: 'filler',
        prism_scores: { hard: 0.05, soft: 0.09, filler: 0.86 },
      },
    ],
    audio_purged_count: 6,
    fillers_blocked_count: 1,
    chatter_ignored_count: 0,
    collision_count: 2,
  }

  const notes: NoteItem[] = [
    {
      id: 'prev_note1',
      title: 'Offline preview mode',
      content: 'Free Render server is waking up. Full Sarvam AI actions sync automatically once online.',
      category: 'general',
      created_at: nowIso,
    },
  ]

  return { ledger, notes }
}
