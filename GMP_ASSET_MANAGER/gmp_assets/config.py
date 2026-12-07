"""Runtime settings, overridable through environment variables."""

import os
from dataclasses import dataclass, field
from typing import Tuple


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass
class Settings:
    db_path: str = field(default_factory=lambda: os.environ.get("GMP_DB_PATH", "gmp_assets.db"))
    # Part 11 §11.300 / Annex 11 §12: session and credential controls
    session_idle_minutes: int = field(default_factory=lambda: _env_int("GMP_SESSION_IDLE_MINUTES", 15))
    max_failed_logins: int = field(default_factory=lambda: _env_int("GMP_MAX_FAILED_LOGINS", 5))
    password_max_age_days: int = field(default_factory=lambda: _env_int("GMP_PASSWORD_MAX_AGE_DAYS", 90))
    password_min_length: int = field(default_factory=lambda: _env_int("GMP_PASSWORD_MIN_LENGTH", 10))
    pbkdf2_iterations: int = field(default_factory=lambda: _env_int("GMP_PBKDF2_ITERATIONS", 310_000))
    # Keyboard-wedge scanners often cannot transmit ASCII 29 (GS / FNC1), so
    # they are configured to send a substitute. These are all treated as GS.
    gs1_separators: Tuple[str, ...] = ("\x1d", "<GS>", "{GS}", "|", "~")
    site_name: str = field(default_factory=lambda: os.environ.get("GMP_SITE_NAME", "GMP Site"))
    # Default label stock and printer resolution (e.g. Brady i3300 = 300 dpi, 2 x 1 in labels)
    label_size: str = field(default_factory=lambda: os.environ.get("GMP_LABEL_SIZE", "2x1"))
    label_dpi: int = field(default_factory=lambda: _env_int("GMP_LABEL_DPI", 300))
    # "qr" (phone cameras and scanners; links to the asset's record) or "code128" (handheld scanners only)
    label_style: str = field(default_factory=lambda: os.environ.get("GMP_LABEL_STYLE", "qr"))
    # Address people use to reach the system; used for links in e-mails
    base_url: str = field(default_factory=lambda: os.environ.get("GMP_BASE_URL", "http://127.0.0.1:8000"))
    # E-mail notifications (Office 365: smtp.office365.com, port 587, STARTTLS). Unset host = e-mail disabled.
    smtp_host: str = field(default_factory=lambda: os.environ.get("GMP_SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: _env_int("GMP_SMTP_PORT", 587))
    smtp_user: str = field(default_factory=lambda: os.environ.get("GMP_SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: os.environ.get("GMP_SMTP_PASSWORD", ""))
    smtp_from: str = field(default_factory=lambda: os.environ.get("GMP_SMTP_FROM", ""))
    # Microsoft 365 / Entra ID directory lookup (app registration with User.Read.All application permission)
    m365_tenant_id: str = field(default_factory=lambda: os.environ.get("GMP_M365_TENANT_ID", ""))
    m365_client_id: str = field(default_factory=lambda: os.environ.get("GMP_M365_CLIENT_ID", ""))
    m365_client_secret: str = field(default_factory=lambda: os.environ.get("GMP_M365_CLIENT_SECRET", ""))
