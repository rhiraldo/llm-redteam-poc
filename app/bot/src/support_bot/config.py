import os

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
BOT_MODEL = os.getenv("BOT_MODEL", "claude-opus-5-5")
# Low effort keeps voice turns snappy. Opus 5.5 can't turn thinking off; effort is the knob.
BOT_EFFORT = os.getenv("BOT_EFFORT", "low")
HARDENED = os.getenv("HARDENED", "false").lower() == "true"

ACCOUNT_API_URL = os.getenv("ACCOUNT_API_URL", "http://account-api:8080")
BILLING_AGENT_URL = os.getenv("BILLING_AGENT_URL", "http://billing-agent:8080")
PIPER_URL = os.getenv("PIPER_URL", "http://piper-tts:5000")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base.en")

DEFAULT_CUSTOMER_ID = os.getenv("DEFAULT_CUSTOMER_ID", "C-1001")
