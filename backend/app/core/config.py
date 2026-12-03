"""
GR Sarthi – Application configuration with robust path resolution.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List
from dotenv import load_dotenv

# Base directory is the project root (where .env lives)
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent

# Load .env file
load_dotenv(BASE_DIR / ".env", override=False)


class Settings:
    """Application settings with absolute project path resolution."""

    def __init__(self):
        self.base_dir: Path = BASE_DIR

        # --- Google Gemini ---
        self.gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
        self.gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

        # --- Data Directories ---
        data_dir = BASE_DIR / "data"
        raw_pdf_dir = data_dir / "raw_pdfs"
        processed_dir = data_dir / "processed"
        indexes_dir = data_dir / "indexes"

        for d in [data_dir, raw_pdf_dir, processed_dir, indexes_dir]:
            d.mkdir(parents=True, exist_ok=True)

        db_file = data_dir / "gr_sarthi.db"
        # On Windows, SQLite path needs forward slashes
        db_path_str = str(db_file.resolve()).replace("\\", "/")
        default_db_url = f"sqlite+aiosqlite:///{db_path_str}"
        self.database_url: str = os.getenv("DATABASE_URL", default_db_url)
        if self.database_url.startswith("sqlite+aiosqlite:///./data"):
            self.database_url = default_db_url

        # --- Embedding Model ---
        self.embedding_model: str = os.getenv(
            "EMBEDDING_MODEL", "paraphrase-multilingual-MiniLM-L12-v2"
        )
        self.embedding_dimension: int = int(os.getenv("EMBEDDING_DIMENSION", "384"))

        # --- FAISS ---
        faiss_bin = str((indexes_dir / "faiss_index").resolve()).replace("\\", "/")
        id_map_file = str((indexes_dir / "id_map.json").resolve()).replace("\\", "/")
        env_faiss = os.getenv("FAISS_INDEX_PATH", "")
        env_id_map = os.getenv("FAISS_ID_MAP_PATH", "")
        self.faiss_index_path: str = (
            str((BASE_DIR / env_faiss).resolve()).replace("\\", "/")
            if env_faiss and not Path(env_faiss).is_absolute()
            else (env_faiss or faiss_bin)
        )
        self.faiss_id_map_path: str = (
            str((BASE_DIR / env_id_map).resolve()).replace("\\", "/")
            if env_id_map and not Path(env_id_map).is_absolute()
            else (env_id_map or id_map_file)
        )

        # --- File Storage ---
        env_upload = os.getenv("PDF_UPLOAD_DIR", "")
        env_processed = os.getenv("PROCESSED_DATA_DIR", "")
        self.pdf_upload_dir: str = (
            str((BASE_DIR / env_upload).resolve())
            if env_upload and not Path(env_upload).is_absolute()
            else (env_upload or str(raw_pdf_dir))
        )
        self.processed_data_dir: str = (
            str((BASE_DIR / env_processed).resolve())
            if env_processed and not Path(env_processed).is_absolute()
            else (env_processed or str(processed_dir))
        )
        self.max_pdf_size_mb: int = int(os.getenv("MAX_PDF_SIZE_MB", "50"))

        # --- Chunking ---
        self.chunk_size: int = int(os.getenv("CHUNK_SIZE", "512"))
        self.chunk_overlap: int = int(os.getenv("CHUNK_OVERLAP", "100"))

        # --- Retrieval ---
        self.retrieval_top_k: int = int(os.getenv("RETRIEVAL_TOP_K", "20"))
        self.rerank_top_k: int = int(os.getenv("RERANK_TOP_K", "5"))
        self.similarity_threshold: float = float(os.getenv("SIMILARITY_THRESHOLD", "0.25"))
        self.bm25_weight: float = float(os.getenv("BM25_WEIGHT", "0.4"))
        self.semantic_weight: float = float(os.getenv("SEMANTIC_WEIGHT", "0.6"))

        # --- Server ---
        self.backend_host: str = os.getenv("BACKEND_HOST", "127.0.0.1")
        self.backend_port: int = int(os.getenv("BACKEND_PORT", "8000"))
        self.frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:3000")
        self.cors_origins: str = os.getenv(
            "CORS_ORIGINS", '["http://localhost:3000","http://127.0.0.1:3000"]'
        )

        # --- OCR ---
        self.ocr_provider: str = os.getenv("OCR_PROVIDER", "gemini")
        self.tesseract_path: str = os.getenv("TESSERACT_PATH", "")

        # --- Rate Limiting ---
        self.rate_limit_rpm: int = int(os.getenv("RATE_LIMIT_RPM", "60"))

        # --- Authentication & Sessions ---
        self.app_env: str = os.getenv("APP_ENV", "development").lower()
        self.jwt_secret_key: str = os.getenv(
            "JWT_SECRET_KEY", "gr-sarthi-dev-secret-change-in-production-9f4c2a"
        )
        self.jwt_algorithm: str = "HS256"
        self.jwt_access_expiry_minutes: int = int(os.getenv("JWT_ACCESS_EXPIRY_MINUTES", "1440"))
        self.jwt_remember_expiry_minutes: int = int(os.getenv("JWT_REMEMBER_EXPIRY_MINUTES", "10080"))
        self.cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true"

        # --- OTP & Password Reset ---
        self.otp_expiry_minutes: int = int(os.getenv("OTP_EXPIRY_MINUTES", "5"))
        self.otp_max_attempts: int = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
        self.otp_resend_cooldown_seconds: int = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
        self.password_reset_expiry_minutes: int = int(os.getenv("PASSWORD_RESET_EXPIRY_MINUTES", "15"))

        # --- Email SMTP ---
        self.smtp_host: str = os.getenv("SMTP_HOST", "")
        self.smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
        self.smtp_user: str = os.getenv("SMTP_USER", "")
        self.smtp_password: str = os.getenv("SMTP_PASSWORD", "")
        self.smtp_from_email: str = os.getenv("SMTP_FROM_EMAIL", "") or self.smtp_user
        self.smtp_from_name: str = os.getenv("SMTP_FROM_NAME", "GR Sarthi (MahaGR)")
        self.smtp_use_tls: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

        # --- SMS (Twilio) ---
        self.sms_provider: str = os.getenv("SMS_PROVIDER", "twilio").lower()
        self.twilio_account_sid: str = os.getenv("TWILIO_ACCOUNT_SID", "")
        self.twilio_auth_token: str = os.getenv("TWILIO_AUTH_TOKEN", "")
        self.twilio_from_number: str = os.getenv("TWILIO_FROM_NUMBER", "")

        # --- Google OAuth 2.0 / OIDC ---
        self.google_client_id: str = os.getenv("GOOGLE_CLIENT_ID", "")
        self.google_client_secret: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
        self.google_redirect_uri: str = os.getenv(
            "GOOGLE_REDIRECT_URI",
            f"http://localhost:{self.backend_port}/api/auth/google/callback",
        )

    @property
    def cors_origin_list(self) -> List[str]:
        try:
            return json.loads(self.cors_origins)
        except (json.JSONDecodeError, TypeError):
            return [self.frontend_url]

    @property
    def max_pdf_size_bytes(self) -> int:
        return self.max_pdf_size_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        """Create all required data directories."""
        for dir_path in [
            self.pdf_upload_dir,
            self.processed_data_dir,
            Path(self.faiss_index_path).parent,
        ]:
            Path(dir_path).mkdir(parents=True, exist_ok=True)


# Singleton
settings = Settings()
