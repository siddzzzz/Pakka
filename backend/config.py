from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Dict, List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sarvamai import SarvamAI

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT_DIR / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sarvam_api_key: str = Field(default="", alias="SARVAM_API_KEY")

    pakka_app_env: str = Field(default="development", alias="PAKKA_APP_ENV")
    pakka_timezone: str = Field(default="Asia/Kolkata", alias="PAKKA_TIMEZONE")
    pakka_default_language: str = Field(default="hi-IN", alias="PAKKA_DEFAULT_LANGUAGE")
    pakka_database_path: str = Field(default="./backend/pakka.db", alias="PAKKA_DATABASE_PATH")
    pakka_cors_origins: str = Field(
        default="http://localhost:5199,http://127.0.0.1:5199",
        alias="PAKKA_CORS_ORIGINS",
    )

    pakka_enable_credit_guard: bool = Field(default=True, alias="PAKKA_ENABLE_CREDIT_GUARD")
    pakka_rate_limit_per_min: int = Field(default=20, alias="PAKKA_RATE_LIMIT_PER_MIN")
    pakka_daily_paid_limit: int = Field(default=200, alias="PAKKA_DAILY_PAID_LIMIT")
    pakka_max_audio_seconds: float = Field(default=30.0, alias="PAKKA_MAX_AUDIO_SECONDS")
    pakka_min_audio_seconds: float = Field(default=1.2, alias="PAKKA_MIN_AUDIO_SECONDS")

    sarvam_llm_model: str = Field(default="sarvam-105b-conversations", alias="SARVAM_LLM_MODEL")
    sarvam_prism_model: str = Field(default="sarvam-prism", alias="SARVAM_PRISM_MODEL")
    sarvam_dictate_model: str = Field(default="dictate-v1", alias="SARVAM_DICTATE_MODEL")
    sarvam_saaras_model: str = Field(default="saaras:v4", alias="SARVAM_SAARAS_MODEL")
    sarvam_bulbul_model: str = Field(default="bulbul:v3", alias="SARVAM_BULBUL_MODEL")
    sarvam_bulbul_speaker: str = Field(default="shubh", alias="SARVAM_BULBUL_SPEAKER")
    sarvam_mayura_model: str = Field(default="mayura:v1", alias="SARVAM_MAYURA_MODEL")
    sarvam_token_factory_base_url: str = Field(
        default="https://api.sarvam.ai/v2",
        alias="SARVAM_TOKEN_FACTORY_BASE_URL",
    )
    sarvam_token_factory_models: str = Field(
        default="qwen38-27b,gemma4,deepseekv4.1-flash-1214",
        alias="SARVAM_TOKEN_FACTORY_MODELS",
    )

    sarvam_cowork_agent_id: str = Field(default="", alias="SARVAM_COWORK_AGENT_ID")
    sarvam_voice_agent_app_id: str = Field(default="", alias="SARVAM_VOICE_AGENT_APP_ID")
    sarvam_voice_agent_org_id: str = Field(default="", alias="SARVAM_VOICE_AGENT_ORG_ID")
    sarvam_voice_agent_workspace_id: str = Field(default="", alias="SARVAM_VOICE_AGENT_WORKSPACE_ID")
    sarvam_cloned_voice_id: str = Field(default="", alias="SARVAM_CLONED_VOICE_ID")

    gmail_imap_host: str = Field(default="imap.gmail.com", alias="GMAIL_IMAP_HOST")
    gmail_imap_user: str = Field(default="", alias="GMAIL_IMAP_USER")
    gmail_imap_app_password: str = Field(default="", alias="GMAIL_IMAP_APP_PASSWORD")
    gmail_max_scan: int = Field(default=8, alias="GMAIL_MAX_SCAN")

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.pakka_cors_origins.split(",") if o.strip()]

    @property
    def token_factory_models_list(self) -> List[str]:
        return [m.strip() for m in self.sarvam_token_factory_models.split(",") if m.strip()]

    @property
    def resolved_db_path(self) -> Path:
        p = Path(self.pakka_database_path)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()

# 10 Indian languages + English (maxes out leaderboard language bonus: 10 x 2 = 20 pts)
SUPPORTED_LANGUAGES: List[Dict[str, str]] = [
    {"code": "hi-IN", "name": "Hindi", "native": "हिन्दी", "speaker": "shubh"},
    {"code": "bn-IN", "name": "Bengali", "native": "বাংলা", "speaker": "shubh"},
    {"code": "ta-IN", "name": "Tamil", "native": "தமிழ்", "speaker": "shubh"},
    {"code": "te-IN", "name": "Telugu", "native": "తెలుగు", "speaker": "shubh"},
    {"code": "kn-IN", "name": "Kannada", "native": "ಕನ್ನಡ", "speaker": "shubh"},
    {"code": "ml-IN", "name": "Malayalam", "native": "മലയാളം", "speaker": "shubh"},
    {"code": "mr-IN", "name": "Marathi", "native": "मराठी", "speaker": "shubh"},
    {"code": "gu-IN", "name": "Gujarati", "native": "ગુજરાતી", "speaker": "shubh"},
    {"code": "pa-IN", "name": "Punjabi", "native": "ਪੰਜਾਬੀ", "speaker": "shubh"},
    {"code": "od-IN", "name": "Odia", "native": "ଓଡ଼ିଆ", "speaker": "shubh"},
    {"code": "en-IN", "name": "English (IN)", "native": "English", "speaker": "shubh"},
]

LANGUAGE_MAP: Dict[str, Dict[str, str]] = {lang["code"]: lang for lang in SUPPORTED_LANGUAGES}

BULBUL_VOICES: List[Dict[str, str]] = [
    {"id": "shubh", "label": "Shubh", "style": "Warm · Default"},
    {"id": "priya", "label": "Priya", "style": "Clear · Friendly"},
    {"id": "rahul", "label": "Rahul", "style": "Calm · Steady"},
    {"id": "neha", "label": "Neha", "style": "Bright · Energetic"},
    {"id": "pooja", "label": "Pooja", "style": "Soft · Polite"},
    {"id": "rohan", "label": "Rohan", "style": "Crisp · Direct"},
    {"id": "kavya", "label": "Kavya", "style": "Warm · Conversational"},
    {"id": "dev", "label": "Dev", "style": "Grounded · Coach"},
]
VALID_BULBUL_VOICE_IDS = {v["id"] for v in BULBUL_VOICES}

PRISM_THRESHOLDS: Dict[str, float] = {
    "hard": 0.80,
    "soft": 0.40,
    "deferral_loop": 0.65,
}

SARVAM_PRODUCTS_CATALOG: List[Dict[str, str]] = [
    {
        "id": "dictate",
        "name": "Dictate",
        "layer": "core",
        "role": "Ambient Hinglish/English speech to clean punctuated text (RAM-only).",
        "file": "backend/services/stt_service.py",
    },
    {
        "id": "saaras",
        "name": "Saaras",
        "layer": "core",
        "role": "Regional Indian speech-to-text & translation across 10 languages.",
        "file": "backend/services/stt_service.py",
    },
    {
        "id": "sarvam_105b",
        "name": "Sarvam 105B",
        "layer": "core",
        "role": "Strict JSON commitment extraction, IST time resolution, collision check & debrief synthesis.",
        "file": "backend/services/llm_service.py",
    },
    {
        "id": "sarvam_prism",
        "name": "Sarvam Prism",
        "layer": "core",
        "role": "Dual probability gates: Sincerity (hard/soft/filler) & Deferral Risk.",
        "file": "backend/services/prism_service.py",
    },
    {
        "id": "cowork",
        "name": "Cowork",
        "layer": "core",
        "role": "Managed Agent drafting First-Mile Action Packs (.ics, GCal, WhatsApp, 3-step plan).",
        "file": "backend/services/cowork_service.py",
    },
    {
        "id": "voice_agents",
        "name": "Voice Agents",
        "layer": "core",
        "role": "60-second Circuit Breaker voice sprint when a task is deferred twice.",
        "file": "backend/services/voice_agent_service.py",
    },
    {
        "id": "document_ai",
        "name": "Document AI",
        "layer": "power",
        "role": "Parses PDF notices, landlord letters & bills into structured obligations.",
        "file": "backend/services/doc_service.py",
    },
    {
        "id": "mayura",
        "name": "Mayura / Translate",
        "layer": "power",
        "role": "Translates drafts & debriefs into 10 Indian languages.",
        "file": "backend/services/translate_service.py",
    },
    {
        "id": "bulbul",
        "name": "Bulbul",
        "layer": "power",
        "role": "Spoken 9 PM daily debrief & T-0 commitment reminders.",
        "file": "backend/services/tts_service.py",
    },
    {
        "id": "content_studio",
        "name": "Content Studio",
        "layer": "power",
        "role": "Instant voice cloning for Future-You self-cloned deadline nudges.",
        "file": "backend/services/clone_service.py",
    },
    {
        "id": "token_factory",
        "name": "Token Factory",
        "layer": "power",
        "role": "Multi-model cross-verification (Qwen, Gemma, DeepSeek) via OpenAI-compatible API.",
        "file": "backend/services/token_factory_service.py",
    },
]


@lru_cache(maxsize=1)
def get_sarvam_client() -> SarvamAI:
    if not settings.sarvam_api_key:
        raise RuntimeError("SARVAM_API_KEY is not set. Copy .env.example to .env and add your key.")
    return SarvamAI(api_subscription_key=settings.sarvam_api_key)
