from multiprocessing.sharedctypes import Value
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
from pathlib import Path
from pydantic import SecretStr, model_validator


# Kept module-level, not class attributes: a bare class attribute on a
# BaseSettings becomes a settings field unless annotated ClassVar.

_KAFKA_SECURITY_PROTOCOLS = {"PLAINTEXT", "SSL", "SASL_PLAINTEXT", "SASL_SSL"}
_KAFKA_SASL_MECHANISMS = {"PLAIN", "SCRAM-SHA-256", "SCRAM-SHA-512"}

class Settings(BaseSettings):
    # Kafka
    KAFKA_BOOTSTRAP_SERVERS: str
    KAFKA_TOPIC: str

    # Kafka client security
    # Defaults are the local docker-compose case: no encyption, no login.
    KAFKA_SECURITY_PROTOCOL: str = "PLAINTEXT"
    KAFKA_SASL_MECHANISM:  Optional[str] = None

    KAFKA_SASL_USERNAME: Optional[str] = None
    KAFKA_SASL_PASSWORD: Optional[SecretStr] = None
    KAFKA_SASL_CAFILE: Optional[str] = None # provider ca.pem; omit to use the system trust store
    
    # OpenSearch
    OPENSEARCH_ENDPOINT: Optional[str] = None
    OPENSEARCH_USERNAME: Optional[str] = None
    OPENSEARCH_PASSWORD: Optional[str] = None
    OPENSEARCH_INDEX_PATTERN: str = "logstash-*"
    
    # LLM
    LLM_PROVIDER: str = "gemini"
    LLM_MODEL_NAME: str = "gemini-2.5-flash"
    LLM_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    
    # GitHub
    GITHUB_TOKEN: Optional[str] = None
    GITHUB_REPO_URLS: Optional[str] = None # Comma-separated list of repos, e.g., https://github.com/org/repo1,https://github.com/org/repo2
    
    # Notifications & Routing
    SLACK_WEBHOOK_URL: Optional[str] = None
    
    # SMTP Email Notifier (Optional fallback)
    SMTP_SERVER: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USERNAME: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    ALERT_TO_EMAIL: Optional[str] = None
    
    DEDUP_WINDOW_MINUTES: int = 15
    MAGIC_LINK_EXPIRY_HOURS: int = 1
    JWT_SECRET: str
    EXPLORE_PASSWORD: str
    EXPLORE_SESSION_EXPIRY_HOURS: int = 12
    CHAT_UI_BASE_URL: str

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @model_validator(mode="after")
    def _validate_kafka_security(self) -> "Settings":
        """
        Reject an unusable kafka security config at import time

        This runs when Settings() is constructed at the bottom of this module,
        so a bad config kills the process before the consumer's reconnect loop
        can hide it behind a generic 'retrying in 5 seconds' warning.
        """

        protocol = (self.KAFKA_SECURITY_PROTOCOL or "PLAINTEXT").strip().upper()
        if protocol not in _KAFKA_SECURITY_PROTOCOLS:
            raise ValueError(
                f"KAFKA_SECURITY_PROTOCOL={self.KAFKA_SECURITY_PROTOCOL!r} is not valid."
                f"Use one of: {', '.join(sorted(_KAFKA_SECURITY_PROTOCOLS))}."
            )
        self.KAFKA_SECURITY_PROTOCOL = protocol

        uses_sasl = protocol.startswith("SASL_") # SASL_PLAINTEXT, SASL_SSL
        uses_tls = protocol.endswith("SSL") # SSL, SASL_SSL

        if uses_sasl:
            mechanism = (self.KAFKA_SASL_MECHANISM or "").strip().upper()
            if not mechanism:
                raise ValueError(
                    f"KAFKA_SECURITY_PROTOCOL={protocol} requires KAFKA_SASL_MECHANISM. "
                    f"Use one of {", ".join(sorted(_KAFKA_SASL_MECHANISMS))}"
                    "(Aiven's free kafka tier uses SCRAM-SHA-256)."
                )
            if mechanism not in _KAFKA_SASL_MECHANISMS:
                raise ValueError(
                    f"KAFKA_SASL_MECHANISM={self.KAFKA_SASL_MECHANISM!r} is not supported. "
                    f"Use one of: {', '.join(sorted(_KAFKA_SASL_MECHANISMS))}."
                )
            self.KAFKA_SASL_MECHANISM = mechanism

            missing = [
                name
                for name, value in (
                    ("KAFKA_SASL_USERNAME", self.KAFKA_SASL_USERNAME),
                    ("KAFKA_SASL_PASSWORD", self.KAFKA_SASL_PASSWORD),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    f"KAFKA_SECURITY_PROTOCOL={protocol} requires {' and'.join(missing)}. "
                    "Take the credentials from the kafka provider's service page."
                )
        elif self.KAFKA_SASL_USERNAME or self.KAFKA_SASL_PASSWORD:
            raise ValueError(
                f"KAFKA_SASL_USERNAME/KAFKA_SASL_PASSWORD are set but "
                f"KAFKA_SECURITY_PROTOCOL={protocol} does not use SASL, so they would be "
                "ignored and the connection would be unauthenticated. "
                "Set KAFKA_SECURITY_PROTOCOL=SASL_SSL or unset the credentials."
            )

        if self.KAFKA_SASL_CAFILE:
            if not uses_tls:
                raise ValueError(
                    f"KAFKA_SSL_CAFILE is set but KAFKA_SECURITY_PROTOCOL={protocol} "
                    "is not encrypted, so the CA would be ignored. "
                    "Set KAFKA_SECURITY_PROTOCOL=SASL_SSL (or SSL) or unset KAFKA_SSL_CAFILE."
                )
            ca_path = Path(self.KAFKA_SASL_CAFILE).expanduser()
            if not ca_path.is_file():
                raise ValueError(
                    f"KAFKA_SSL_CAFILE={self.KAFKA_SASL_CAFILE!r} does not exist. "
                    "Inside Docker this must be the path the ca.pem is mounted at "
                    "(see docker-compose.yml), not the path on the host"
                )
            self.KAFKA_SASL_CAFILE = str(ca_path)

        return self


settings = Settings()
