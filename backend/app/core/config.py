"""Zentrale Infrastrukturkonfiguration aus Umgebungsvariablen und Docker-Secrets.

Fachliche Konfiguration (LDAP, Sitzungszeiten, Design …) liegt in der Datenbank und ist
ohne Neustart änderbar. Hier stehen nur Werte, die zum Start der Prozesse nötig sind.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRETS_DIR = "/run/secrets"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VEREIN_",
        secrets_dir=_SECRETS_DIR if Path(_SECRETS_DIR).is_dir() else None,
        extra="ignore",
    )

    environment: Literal["production", "development", "test"] = "production"
    log_level: str = "INFO"

    # Datenbank – entweder vollständige URLs (Entwicklung/Test) oder Einzelwerte (Produktion).
    database_url: SecretStr | None = None
    database_migration_url: SecretStr | None = None
    db_host: str = "db"
    db_port: int = 5432
    db_name: str = "verein"
    db_app_user: str = "verein_app"
    db_app_password: SecretStr | None = None
    db_owner_user: str = "verein_owner"
    db_owner_password: SecretStr | None = None
    db_pool_size: int = 10

    redis_url: str = "redis://redis:6379/0"
    redis_password: SecretStr | None = None

    # 32 Byte, Base64-kodiert. Erzeugung: scripts/generate-secrets.sh
    master_key: SecretStr | None = None

    session_cookie_secure: bool = True
    api_docs_enabled: bool = False

    # Windows-Anmeldung (Kerberos, 0.5.5): Keytab des Dienstkontos als Docker-Secret. Leere Datei = nicht eingerichtet.
    kerberos_keytab: Path = Path("/run/secrets/kerberos.keytab")
    # Optional: nur diesen Dienstprinzipal annehmen, z. B. HTTP/verein.example.de@EXAMPLE.DE
    kerberos_service_principal: str = ""

    # Maximale Dauer einer LDAP-Anfrage während einer Benutzeranfrage (Sekunden)
    ldap_request_timeout: int = Field(default=5, ge=1, le=30)

    # Ablage der Dokumente und Belege ab Phase 0.2 (Docker-Volume, nicht öffentlich erreichbar, TA-B02)
    documents_dir: Path = Path("/data/documents")

    # Virenscanner (clamd, INSTREAM-Protokoll) im internen Netz
    clamav_host: str = "clamav"
    clamav_port: int = 3310
    clamav_timeout: int = Field(default=120, ge=5, le=600)

    # Prüfwerkzeug der KoSIT für E-Rechnungen (0.3.8, ADR 0003) als Daemon im internen Netz, ohne Internetzugang
    einvoice_validator_url: str = "http://einvoice-validator:8080/"
    einvoice_validator_timeout: int = Field(default=60, ge=5, le=300)

    # Bankabruf (0.4.4, ADR 0001): Simulationsadapter ohne Bankverbindung, nur für Test- und Schulungsinstallationen.
    # Standard aus; ein echter Bankadapter (FinTS) folgt nach Klärung von OE-04.
    banking_simulation: bool = False
    # FinTS-Abruf nur lesend (0.9.1, ADR 0001, FT-1/FT-2): nur mit Schalter; Banken und Produkt-ID pflegt die
    # Administration unter sys, der Server der FinTS-Adresse muss in dieser Positivliste stehen (kommagetrennt).
    banking_fints: bool = False
    fints_allowed_hosts: str = ""

    # Übungsinstallation (0.9.4, AB-2): Kennzeichnung „ÜBUNG“ auf jeder Seite und in jedem PDF, kein E-Mail-Versand,
    # kein echter Bankabruf (FinTS aus, nur die Simulation). Nur für getrennte Schulungsinstallationen.
    training_mode: bool = False

    @property
    def fints_hosts(self) -> frozenset[str]:
        return frozenset(h.strip().lower().rstrip(".") for h in self.fints_allowed_hosts.split(",") if h.strip())

    @model_validator(mode="after")
    def _check(self) -> "Settings":
        if self.environment == "production" and not self.session_cookie_secure:
            raise ValueError("VEREIN_SESSION_COOKIE_SECURE darf in Produktion nicht deaktiviert werden.")
        return self

    def _compose_url(self, user: str, password: SecretStr | None) -> str:
        pw = quote(password.get_secret_value(), safe="") if password else ""
        return f"postgresql+psycopg://{quote(user, safe='')}:{pw}@{self.db_host}:{self.db_port}/{self.db_name}"

    @property
    def app_database_url(self) -> str:
        if self.database_url:
            return self.database_url.get_secret_value()
        return self._compose_url(self.db_app_user, self.db_app_password)

    @property
    def migration_database_url(self) -> str:
        if self.database_migration_url:
            return self.database_migration_url.get_secret_value()
        if self.db_owner_password:
            return self._compose_url(self.db_owner_user, self.db_owner_password)
        return self.app_database_url

    @property
    def redis_dsn(self) -> str:
        """Redis-URL inklusive Passwort aus dem Docker-Secret (falls gesetzt)."""
        if not self.redis_password:
            return self.redis_url
        scheme, rest = self.redis_url.split("://", 1)
        rest = rest.split("@", 1)[-1]
        return f"{scheme}://:{quote(self.redis_password.get_secret_value(), safe='')}@{rest}"

    @property
    def session_cookie_name(self) -> str:
        # Das Präfix __Host- erzwingt im Browser Secure, Path=/ und keine Domain.
        return "__Host-vr_session" if self.session_cookie_secure else "vr_session"


@lru_cache
def get_settings() -> Settings:
    return Settings()
