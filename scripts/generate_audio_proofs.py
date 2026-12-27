"""Generate 6 real compact Bulbul v3 MP3 audio proof clips in docs/audio/."""

from __future__ import annotations

import base64
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.services.tts_service import synthesize_speech  # noqa: E402

OUT_DIR = ROOT / "docs" / "audio"
OUT_DIR.mkdir(parents=True, exist_ok=True)

CLIPS = [
    ("01-hindi-stressed-empathy.mp3", "hi-IN", "जी, कल आपका interview है इसलिए तनाव स्वाभाविक है। मैंने prep brief तैयार कर दिया है, चिंता मत कीजिए।"),
    ("02-hinglish-3h-range.mp3", "hi-IN", "Ji, aapki kal 11 AM se 2 PM tak ki shopping block schedule kar di hai — 12:30 PM Dentist se overlap dikh raha hai."),
    ("03-tamil-mirror-bill.mp3", "ta-IN", "சரி, நாளை காலை 10 மணிக்கு மின்சார கட்டணம் செலுத்தும் நினைவூட்டல் சேர்க்கப்பட்டுள்ளது."),
    ("04-telugu-mirror-bill.mp3", "te-IN", "సరే, రేపు ఉదయం 10 గంటలకు కరెంట్ బిల్లు కట్టే రిమైండర్ సేవ్ చేయబడింది."),
    ("05-no-delay-circuit-breaker.mp3", "hi-IN", "Kripya electricity bill ko delay mat kijiye — bas 2 minute mein pehla step complete karte hain."),
    ("06-excuses-mirror-debrief.mp3", "en-IN", "Tonight's Excuses Mirror: you deferred tasks twice saying mood nahi hai. Try picking just your top 3 promises tomorrow morning."),
]

meta = []
for fname, lang, text in CLIPS:
    res = synthesize_speech(text, language_code=lang)
    b64 = res.get("audio_base64")
    if b64:
        raw = base64.b64decode(b64)
        (OUT_DIR / fname).write_bytes(raw)
        print(f"SAVED {fname} ({len(raw):,} bytes, {lang})")
        meta.append({"file": fname, "lang": lang, "bytes": len(raw), "text": text, "engine": res.get("engine")})
    else:
        print(f"FAILED {fname}: {res.get('error')}")

(OUT_DIR / "manifest.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Total clips saved: {len(meta)}/{len(CLIPS)}")
