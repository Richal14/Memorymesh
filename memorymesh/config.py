"""Settings, read from environment variables or a local .env file.

Values are read inside functions (not once at import time) so that tests can
change an environment variable and see the new value immediately.
"""

import os

from dotenv import load_dotenv

# Copy .env values into os.environ. If there is no .env file this does nothing,
# and it never overwrites variables that are already set.
load_dotenv()

DEFAULT_DB_PATH = "data/memorymesh.db"

# Defaults point at Groq's free tier. .env.example shows how to switch to Gemini.
DEFAULT_LLM_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_LLM_MODEL = "llama-3.3-70b-versatile"

# Give up on an LLM request after this many seconds and fall back to the rules.
LLM_TIMEOUT_SECONDS = 20


def db_path() -> str:
    """Where the memory is stored: a SQLite file, or a PostgreSQL address.

    Online, the host sets DATABASE_URL (a postgresql://... address, kept secret
    in the host's settings, never in the code). Locally it's a SQLite file.
    """
    return (os.getenv("DATABASE_URL", "").strip()
            or os.getenv("MEMORYMESH_DB_PATH") or DEFAULT_DB_PATH)


def llm_api_key() -> str:
    """The LLM API key, or an empty string when none is set."""
    return os.getenv("LLM_API_KEY", "").strip()


def llm_configured() -> bool:
    """True when an LLM API key is present."""
    return bool(llm_api_key())


def llm_judges_conflicts() -> bool:
    """May the AI judge conflicts (REPLACE / COEXIST / …), or only read sentences?

    On by default. The online server turns it off (LLM_JUDGES_CONFLICTS=false):
    its free AI model is slow and judged conflicts worse than the built-in rules,
    which are instant, tested and benchmarked.
    """
    return os.getenv("LLM_JUDGES_CONFLICTS", "true").strip().lower() not in {"false", "0", "no", "off"}


def llm_base_url() -> str:
    """Address of the OpenAI-compatible API (Groq, Gemini, ...)."""
    return os.getenv("LLM_BASE_URL", "").strip() or DEFAULT_LLM_BASE_URL


def llm_model() -> str:
    """Name of the model to ask, e.g. "llama-3.3-70b-versatile"."""
    return os.getenv("LLM_MODEL", "").strip() or DEFAULT_LLM_MODEL


def _int_setting(name: str, default: int) -> int:
    """A whole-number setting; the default when it's missing or not a number."""
    try:
        return int(os.getenv(name, "").strip())
    except ValueError:
        return default


def writes_per_minute() -> int:
    """Rate limit: changes (POST requests) one visitor may send per minute. 0 = no limit."""
    return _int_setting("MEMORYMESH_WRITES_PER_MINUTE", 60)


def reads_per_minute() -> int:
    """Rate limit: all requests one visitor may send per minute. 0 = no limit."""
    return _int_setting("MEMORYMESH_READS_PER_MINUTE", 600)


# ---------------------------------------------------------------------------
# Voice typing (memorymesh/voice.py): Groq's free Whisper speech-to-text.
# Only used by phones/browsers without good built-in speech recognition.
# ---------------------------------------------------------------------------
GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_VOICE_MODEL = "whisper-large-v3-turbo"


def groq_api_key() -> str:
    """The Groq key for speech-to-text, or an empty string (set on Render only)."""
    return os.getenv("GROQ_API_KEY", "").strip()


def cloudflare_account_id() -> str:
    """Cloudflare account ID for Workers AI speech-to-text (set on Render only)."""
    return os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()


def cloudflare_api_token() -> str:
    """Cloudflare API token with Workers AI permission (secret; set on Render only)."""
    return os.getenv("CLOUDFLARE_API_TOKEN", "").strip()


def voice_service() -> str:
    """Which service turns recordings into text: "cloudflare", "groq" or "" (none).

    Cloudflare first: its free allowance comes back every day. Both run the
    same Whisper model, so the results are the same.
    """
    if cloudflare_account_id() and cloudflare_api_token():
        return "cloudflare"
    if groq_api_key():
        return "groq"
    return ""


def voice_configured() -> bool:
    """True when recorded voice can be turned into text on this server."""
    return bool(voice_service())


def voice_model() -> str:
    """Which Whisper model to use (override with VOICE_MODEL)."""
    return os.getenv("VOICE_MODEL", "").strip() or DEFAULT_VOICE_MODEL
