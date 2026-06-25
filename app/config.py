import os


def _require(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name} (set it in .env)")
    return value


class Config:
    SECRET_KEY = _require("SECRET_KEY")
    FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"

    DATABASE_URL = _require("DATABASE_URL")
    STORAGE_ROOT = _require("STORAGE_ROOT")
    REDIS_URL = _require("REDIS_URL")

    AZURE_SPEECH_KEY = _require("AZURE_SPEECH_KEY")
    AZURE_SPEECH_REGION = _require("AZURE_SPEECH_REGION")

    AZURE_TRANSLATOR_KEY = _require("AZURE_TRANSLATOR_KEY")
    AZURE_TRANSLATOR_REGION = _require("AZURE_TRANSLATOR_REGION")
    AZURE_TRANSLATOR_ENDPOINT = _require("AZURE_TRANSLATOR_ENDPOINT")

    MAX_CONTENT_LENGTH = 500 * 1024 * 1024  # 500 MB
