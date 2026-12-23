"""Application configuration loaded from config.yaml and environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parent.parent


def resolve_download_limit(limit: int | None = None, *, fallback: int = 0) -> int | None:
    """Return a positive PDF download cap, or None when unlimited (0 / unset)."""
    value = fallback if limit is None else int(limit)
    if value <= 0:
        return None
    return value


class EnvSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    contact_email: str = "you@example.com"
    unpaywall_email: str = ""
    semantic_scholar_api_key: str = ""
    core_api_key: str = ""
    springer_api_key: str = ""
    elsevier_api_key: str = ""
    ieee_api_key: str = ""
    ncbi_api_key: str = ""
    nasa_ads_token: str = ""
    github_token: str = ""
    max_concurrent_requests: int = 8
    max_concurrent_downloads: int = 3
    request_timeout_seconds: float = 15
    download_timeout_seconds: float = 120
    max_redirects: int = 5
    database_path: str = "data/research.db"
    mysql_host: str = ""
    mysql_port: int = 3306
    mysql_user: str = ""
    mysql_password: str = ""
    mysql_database: str = "research_collector"
    mysql_socket: str = ""
    settings_sqlite_path: str = "data/settings.db"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_admin_emails: str = ""
    elibrary_sso_secret: str = ""
    elibrary_sso_max_age: int = 60
    elibrary_frame_origins: str = ""
    session_secret: str = ""
    allowed_hosts: str = ""
    trusted_proxy_ips: str = "127.0.0.1"
    https_redirect: bool = False
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    session_max_age: int = 60 * 60 * 24 * 14
    login_max_attempts: int = 5
    login_window_seconds: int = 900
    admin_email: str = ""
    admin_password: str = ""
    admin_name: str = ""
    lms_sync_enabled: bool = False
    lms_root: str = ""
    lms_category: str = "Research Papers"
    lms_db_host: str = ""
    lms_db_port: int | None = None
    lms_db_name: str = ""
    lms_db_user: str = ""
    lms_db_password: str = ""

    @property
    def polite_email(self) -> str:
        return (self.unpaywall_email or self.contact_email).strip()


class RankingConfig(BaseModel):
    title_weight: float = 0.35
    abstract_weight: float = 0.30
    keyword_weight: float = 0.15
    citation_weight: float = 0.10
    recency_weight: float = 0.10
    recency_horizon_years: int = 20
    citation_cap: int = 1000
    semantic_enabled: bool = False
    semantic_model: str = "all-MiniLM-L6-v2"


class DedupConfig(BaseModel):
    title_similarity_threshold: int = 92
    use_fuzzy_title: bool = True


class QueryExpansionConfig(BaseModel):
    enabled: bool = True
    max_expanded: int = 5
    synonyms: dict[str, list[str]] = Field(default_factory=dict)


class RetryConfig(BaseModel):
    max_attempts: int = 2
    base_delay: float = 1.0
    max_delay: float = 30.0
    jitter: float = 0.3


class ProviderConfig(BaseModel):
    enabled: bool = True
    requests_per_second: float = 5.0
    requests_per_second_with_key: float | None = None
    requires_key: bool = False


class TopicConfig(BaseModel):
    name: str
    query: str
    year_from: int | None = None
    year_to: int | None = None
    max_results: int | None = None
    open_access_only: bool = False


class AppConfig(BaseModel):
    name: str = "Cyber Scholar"
    subtitle: str = "Myanmar Space Agency"
    version: str = "2.0.1"
    user_agent: str = "CyberScholar/1.2 (academic research; mailto:{email})"
    library_dir: Path = Path("research_library")
    exports_dir: Path = Path("exports")
    logs_dir: Path = Path("logs")
    fulltext_dir: Path = Path("data/fulltext")
    min_pdf_size_bytes: int = 2048
    max_file_size_bytes: int = 150 * 1024 * 1024
    download_limit: int = 0
    max_filename_length: int = 120
    prefer_https: bool = True
    check_robots_txt: bool = True
    show_paywalled: bool = True
    timezone: str = "UTC"
    default_max_results: int = 50
    cfp_list_limit: int = 30
    default_sort: str = "relevance"
    provider_timeout_seconds: float = 12
    provider_phase_seconds: float = 16
    oa_concurrency: int = 8
    max_concurrent_search_jobs_per_user: int = 2
    ranking: RankingConfig = Field(default_factory=RankingConfig)
    dedup: DedupConfig = Field(default_factory=DedupConfig)
    query_expansion: QueryExpansionConfig = Field(default_factory=QueryExpansionConfig)
    retry: RetryConfig = Field(default_factory=RetryConfig)
    providers: dict[str, ProviderConfig] = Field(default_factory=dict)
    topics: list[TopicConfig] = Field(default_factory=list)
    env: EnvSettings = Field(default_factory=EnvSettings)

    @property
    def uses_mysql(self) -> bool:
        return bool((self.env.mysql_host or "").strip())

    @property
    def database_url(self) -> str:
        if self.uses_mysql:
            host = self.env.mysql_host.strip()
            sock = resolve_mysql_socket(host, self.env.mysql_socket)
            return mysql_url(
                host=host,
                port=self.env.mysql_port,
                user=self.env.mysql_user,
                password=self.env.mysql_password,
                database=self.env.mysql_database or "research_collector",
                unix_socket=sock,
            )
        db_path = ROOT_DIR / self.env.database_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{db_path.as_posix()}"

    def user_agent_header(self) -> str:
        return self.user_agent.format(email=self.env.polite_email)

    def resolve_path(self, path: Path | str) -> Path:
        p = Path(path)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p


MYSQL_CONNECT_TIMEOUT_SECONDS = 2
_LOCAL_MYSQL_HOSTS = {"", "localhost", "127.0.0.1", "::1"}
_MYSQL_SOCKET_CANDIDATES = (
    "/var/run/mysqld/mysqld.sock",
    "/run/mysqld/mysqld.sock",
    "/tmp/mysql.sock",
    "/var/lib/mysql/mysql.sock",
)


def is_local_mysql_host(host: str) -> bool:
    return (host or "").strip().lower() in _LOCAL_MYSQL_HOSTS


def resolve_mysql_socket(host: str, socket: str = "") -> str | None:
    """Prefer a Unix socket for local MariaDB/MySQL. TCP to 127.0.0.1 often times out."""
    explicit = (socket or "").strip()
    if explicit:
        return explicit
    if not is_local_mysql_host(host):
        return None
    for path in _MYSQL_SOCKET_CANDIDATES:
        if Path(path).exists():
            return path
    return None


def mysql_connect_args(host: str, socket: str = "") -> dict[str, object]:
    args: dict[str, object] = {"connect_timeout": MYSQL_CONNECT_TIMEOUT_SECONDS}
    sock = resolve_mysql_socket(host, socket)
    if sock:
        args["unix_socket"] = sock
    return args


def mysql_url(*, host: str, port: int, user: str, password: str, database: str | None, unix_socket: str | None = None) -> str:
    from urllib.parse import quote_plus

    auth = quote_plus(user or "")
    if password:
        auth += ":" + quote_plus(password)
    connect_host = "localhost" if unix_socket else host
    db = f"/{database}" if database else "/"
    return f"mysql+pymysql://{auth}@{connect_host}:{int(port)}{db}?charset=utf8mb4"


def mysql_access_denied_error(user: str, host: str, database: str) -> RuntimeError:
    account = (host or "localhost").strip() or "localhost"
    if account in {"127.0.0.1", "::1"}:
        account = "localhost"
    db = (database or "research_collector").strip()
    name = (user or "cyber_admin").strip()
    return RuntimeError(
        f"MySQL user '{name}'@'{account}' cannot use database `{db}` (error 1044). "
        "As root, run:\n"
        f"  CREATE DATABASE IF NOT EXISTS `{db}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"
        f"  GRANT ALL PRIVILEGES ON `{db}`.* TO '{name}'@'localhost';\n"
        f"  GRANT ALL PRIVILEGES ON `{db}`.* TO '{name}'@'127.0.0.1';\n"
        "  FLUSH PRIVILEGES;"
    )


def parse_size(value: str | int | None, default: int = 150 * 1024 * 1024) -> int:
    if value is None:
        return default
    if isinstance(value, int):
        return value
    text = str(value).strip().upper().replace(" ", "")
    multipliers = (("GB", 1024**3), ("MB", 1024**2), ("KB", 1024), ("B", 1))
    for suffix, mult in multipliers:
        if text.endswith(suffix):
            return int(float(text[: -len(suffix)]) * mult)
    return int(text)


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def _provider_map(raw: dict[str, Any]) -> dict[str, ProviderConfig]:
    return {name: ProviderConfig(**(cfg or {})) for name, cfg in raw.items()}


@lru_cache(maxsize=1)
def load_config(config_path: str | Path | None = None) -> AppConfig:
    yaml_path = Path(config_path) if config_path else ROOT_DIR / "config.yaml"
    data = _load_yaml(yaml_path)
    env = EnvSettings()

    app = data.get("app") or {}
    search = data.get("search") or {}
    ranking_raw = data.get("ranking") or {}
    semantic = ranking_raw.pop("semantic", {}) or {}
    ranking = RankingConfig(
        **{k: v for k, v in ranking_raw.items() if k != "semantic"},
        semantic_enabled=bool(semantic.get("enabled", False)),
        semantic_model=str(semantic.get("model", "all-MiniLM-L6-v2")),
    )
    http = data.get("http") or {}
    retry = RetryConfig(**(http.get("retry") or {}))

    os.environ.setdefault("CONTACT_EMAIL", env.contact_email)

    try:
        from app.utils.time import normalize_timezone, set_active_timezone

        timezone_name = normalize_timezone(str(app.get("timezone") or "UTC"))
        set_active_timezone(timezone_name)
    except Exception:
        timezone_name = "UTC"

    return AppConfig(
        name=app.get("name", "Cyber Scholar"),
        subtitle=app.get("subtitle", "Myanmar Space Agency"),
        version=app.get("version", "1.2.0"),
        user_agent=app.get("user_agent", AppConfig.model_fields["user_agent"].default),
        library_dir=Path(app.get("library_dir", "research_library")),
        exports_dir=Path(app.get("exports_dir", "exports")),
        logs_dir=Path(app.get("logs_dir", "logs")),
        fulltext_dir=Path(app.get("fulltext_dir", "data/fulltext")),
        min_pdf_size_bytes=int(app.get("min_pdf_size_bytes", 2048)),
        max_file_size_bytes=parse_size(app.get("max_file_size")),
        download_limit=int(app.get("download_limit", 0)),
        max_filename_length=int(app.get("max_filename_length", 120)),
        prefer_https=bool(app.get("prefer_https", True)),
        check_robots_txt=bool(app.get("check_robots_txt", True)),
        timezone=timezone_name,
        default_max_results=int(search.get("default_max_results", 50)),
        default_sort=str(search.get("default_sort", "relevance")),
        provider_timeout_seconds=float(search.get("provider_timeout_seconds", 12)),
        provider_phase_seconds=float(search.get("provider_phase_seconds", 16)),
        oa_concurrency=int(search.get("oa_concurrency", 8)),
        max_concurrent_search_jobs_per_user=int(search.get("max_concurrent_search_jobs_per_user", 2)),
        ranking=ranking,
        dedup=DedupConfig(**(data.get("dedup") or {})),
        query_expansion=QueryExpansionConfig(**(data.get("query_expansion") or {})),
        retry=retry,
        providers=_provider_map(data.get("providers") or {}),
        topics=[TopicConfig(**t) for t in (data.get("topics") or [])],
        env=env,
    )


def reload_config() -> AppConfig:
    load_config.cache_clear()
    return load_config()


def get_runtime_config() -> AppConfig:
    """YAML + env defaults, overlaid with MySQL-stored settings and academic sources."""
    cfg = load_config().model_copy(deep=True)
    try:
        from app.database.settings_repository import apply_runtime_overlay

        return apply_runtime_overlay(cfg)
    except Exception:
        return cfg


WEAK_SESSION_SECRETS = {
    "",
    "change-me-in-production-please-use-a-long-random-string",
    "secret",
    "changeme",
    "please-change-me",
}

_EPHEMERAL_SESSION_SECRET = ""
SESSION_SECRET_FILE = ROOT_DIR / "data" / ".session_secret"
DEFAULT_SESSION_MAX_AGE = 60 * 60 * 24 * 14


def session_cookie_max_age() -> int:
    try:
        value = int(load_config().env.session_max_age or 0)
    except Exception:
        try:
            value = int(os.environ.get("SESSION_MAX_AGE") or 0)
        except (TypeError, ValueError):
            value = 0
    if value < 3600:
        return DEFAULT_SESSION_MAX_AGE
    return value


def _read_persisted_session_secret() -> str:
    try:
        stored = SESSION_SECRET_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    return stored if is_strong_secret(stored) else ""


def _write_persisted_session_secret(value: str) -> None:
    path = SESSION_SECRET_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.strip() + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _ensure_persisted_session_secret() -> str:
    stored = _read_persisted_session_secret()
    if stored:
        return stored
    import secrets as _secrets

    created = _secrets.token_urlsafe(48)
    try:
        _write_persisted_session_secret(created)
    except OSError:
        return created
    return created


def app_env() -> str:
    raw = (os.environ.get("APP_ENV") or "").strip().lower()
    if not raw:
        try:
            raw = (load_config().env.app_env or "development").strip().lower()
        except Exception:
            raw = "development"
    if raw in {"prod", "production"}:
        return "production"
    if raw in {"test", "testing"}:
        return "testing"
    return "development"


def is_strong_secret(value: str | None, *, min_bytes: int = 32) -> bool:
    text = (value or "").strip()
    if not text or text.lower() in WEAK_SESSION_SECRETS:
        return False
    return len(text.encode("utf-8")) >= min_bytes


def parse_host_list(value: str | None, *, fallback: tuple[str, ...] = ()) -> list[str]:
    parts = [item.strip() for item in str(value or "").split(",") if item.strip()]
    return parts or list(fallback)


def _configured_allowed_hosts() -> list[str]:
    raw = os.environ.get("ALLOWED_HOSTS")
    if raw is None:
        try:
            raw = load_config().env.allowed_hosts
        except Exception:
            raw = ""
    return parse_host_list(raw)


def allowed_hosts() -> list[str]:
    """Hostnames accepted by TrustedHostMiddleware.

    Development accepts any Host (LAN IP, machine name, port-forward tunnels).
    Production requires an explicit ALLOWED_HOSTS list and still allows loopback
    so local health checks work.
    """
    env = app_env()
    if env == "development":
        return ["*"]

    hosts = list(_configured_allowed_hosts())
    extras = ["localhost", "127.0.0.1", "::1"]
    try:
        bind = (load_config().env.app_host or os.environ.get("APP_HOST") or "").strip()
    except Exception:
        bind = (os.environ.get("APP_HOST") or "").strip()
    if bind and bind not in {"0.0.0.0", "::", "*"}:
        extras.append(bind)
    for host in extras:
        if host not in hosts:
            hosts.append(host)
    if env == "testing" and "testserver" not in hosts:
        hosts.append("testserver")
    return hosts or ["localhost", "127.0.0.1"]


def trusted_proxy_ips() -> list[str]:
    raw = os.environ.get("TRUSTED_PROXY_IPS")
    if raw is None:
        try:
            raw = load_config().env.trusted_proxy_ips
        except Exception:
            raw = "127.0.0.1"
    return parse_host_list(raw, fallback=("127.0.0.1",))


def cookie_secure(request: Any | None = None) -> bool:
    if app_env() == "production":
        return True
    if request is not None:
        host = (getattr(getattr(request, "url", None), "hostname", None) or "").lower()
        if host in {"localhost", "127.0.0.1", "testserver"}:
            return False
    return False


def https_assumed(request: Any | None = None) -> bool:
    if request is not None and str(getattr(getattr(request, "url", None), "scheme", "")) == "https":
        return True
    flag = os.environ.get("HTTPS_REDIRECT", "")
    try:
        configured = load_config().env.https_redirect
    except Exception:
        configured = False
    return app_env() == "production" and (configured or flag.lower() in {"1", "true", "yes"})


def session_secret_value() -> str:
    """Return the cookie-signing secret. Persist it so PM2 restarts keep logins."""
    global _EPHEMERAL_SESSION_SECRET
    try:
        configured = (load_config().env.session_secret or "").strip()
    except Exception:
        configured = (os.environ.get("SESSION_SECRET") or "").strip()
    if is_strong_secret(configured):
        return configured
    persisted = _ensure_persisted_session_secret()
    if is_strong_secret(persisted):
        return persisted
    env = app_env()
    if env == "production":
        raise RuntimeError(
            "SESSION_SECRET is missing or too weak for production. "
            'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    if not _EPHEMERAL_SESSION_SECRET:
        import secrets as _secrets

        _EPHEMERAL_SESSION_SECRET = _secrets.token_urlsafe(48)
    return _EPHEMERAL_SESSION_SECRET


def validate_startup_config(cfg: AppConfig | None = None) -> None:
    """Fail fast on dangerous production configuration."""
    from app.exceptions import ConfigurationError

    cfg = cfg or load_config()
    env = app_env()
    secret = (cfg.env.session_secret or os.environ.get("SESSION_SECRET") or "").strip()
    if not is_strong_secret(secret):
        secret = _read_persisted_session_secret() or _ensure_persisted_session_secret()
    configured_hosts = _configured_allowed_hosts()
    proxies = trusted_proxy_ips()
    if env == "production":
        if not is_strong_secret(secret):
            raise ConfigurationError(
                "SESSION_SECRET is required in production and must be at least 32 bytes of entropy. "
                'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
            )
        if not configured_hosts or "*" in configured_hosts or "0.0.0.0" in configured_hosts:
            raise ConfigurationError(
                "ALLOWED_HOSTS must be an explicit hostname list in production "
                "(the name you type in the browser, e.g. research.example.com)."
            )
        if not proxies or "*" in proxies:
            raise ConfigurationError("TRUSTED_PROXY_IPS must not be '*' in production. Example: 127.0.0.1")
        if not (cfg.env.mysql_host or "").strip():
            raise ConfigurationError(
                "Production requires MySQL for the paper library and settings. "
                "Set MYSQL_HOST, MYSQL_PORT, MYSQL_USER, MYSQL_PASSWORD, and MYSQL_DATABASE in .env."
            )
    if env not in {"development", "testing", "production"}:
        raise ConfigurationError(f"Invalid APP_ENV: {env}")
    if cfg.env.max_concurrent_requests < 1 or cfg.env.max_concurrent_downloads < 1:
        raise ConfigurationError("Concurrency limits must be >= 1.")
    if cfg.env.max_redirects < 0 or cfg.env.max_redirects > 20:
        raise ConfigurationError("MAX_REDIRECTS must be between 0 and 20.")
