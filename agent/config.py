"""Agent settings, all overridable with environment variables (see .env.example)."""
import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(REPO_ROOT / ".env")

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "retail-project-455206")
BQ_LOCATION = os.getenv("BQ_LOCATION", "us-central1")
MARTS_DATASET = os.getenv("BQ_MARTS_DATASET", "retail_marts")

# Read-only service account for the assistant (BigQuery Data Viewer + Job User)
_keyfile = Path(os.getenv("ASSISTANT_KEYFILE", "credentials/assistant-sa.json"))
ASSISTANT_KEYFILE = str(_keyfile if _keyfile.is_absolute() else REPO_ROOT / _keyfile)

MAX_BYTES_PER_QUERY = int(os.getenv("AGENT_MAX_BYTES", 200_000_000))  # 200 MB; marts are ~50 MB
MAX_ROWS = int(os.getenv("AGENT_MAX_ROWS", 200))
MAX_SQL_ATTEMPTS = int(os.getenv("AGENT_MAX_SQL_ATTEMPTS", 3))

# OpenAI-compatible endpoints: one client for commercial and open-source models
PROVIDERS = {
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "api_key_env": "GEMINI_API_KEY",
        "default_model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
        "reasoning_effort": os.getenv("GEMINI_REASONING_EFFORT", "low"),
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "default_model": os.getenv("OPENROUTER_MODEL", "qwen/qwen-2.5-72b-instruct"),
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "default_model": os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
    },
}
DEFAULT_PROVIDER = os.getenv("AGENT_PROVIDER", "gemini")
