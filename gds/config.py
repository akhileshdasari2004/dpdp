"""Settings loaded from environment variables. Fails closed on missing or weak keys."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
MIN_KEY_LENGTH = 32
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigError(RuntimeError):
    """Raised when configuration is missing or unsafe. Never includes key values."""


def parse_allowed_hosts(value: str) -> frozenset[str]:
    """GDS_PROVIDER_ALLOWED_HOSTS: comma-separated host names or IP literals. No wildcards, no ports, no schemes."""
    hosts = set()
    for item in value.split(","):
        item = item.strip().lower()
        if not item:
            continue
        if any(ch in item for ch in "*/:@ ") and not item.startswith("["):
            raise ConfigError("GDS_PROVIDER_ALLOWED_HOSTS entries must be bare host names or IP addresses")
        hosts.add(item)
    return frozenset(hosts)


def validate_provider_url(url: str, allowed_hosts: frozenset[str] = frozenset()) -> str:
    """Egress allowlist for the provider URL.

    - http(s) only, with a host, and no user name or password in the URL.
    - Loopback hosts (localhost, 127.0.0.1, ::1) are always allowed.
    - Any other host must be listed explicitly in GDS_PROVIDER_ALLOWED_HOSTS. Private ranges and DNS names are
      not allowed by pattern: a name is allowed only if it is listed.
    - A non-loopback host must use https, so request text is never sent in clear.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("provider URL must be an http(s) URL with a host")
    if parsed.username is not None or parsed.password is not None:
        raise ConfigError("provider URL must not contain credentials")
    host = parsed.hostname.lower()
    if host in LOCAL_HOSTS:
        return url
    if host not in allowed_hosts:
        raise ConfigError("provider host is not in GDS_PROVIDER_ALLOWED_HOSTS")
    if parsed.scheme != "https":
        raise ConfigError("a non-local provider must be reached over https")
    return url


# Detection profiles. "strict" is the default (no optional model). "standard" is kept as an explicit compatibility
# option. "ml" is strict plus the optional NER model, and it refuses to start without GDS_NER_MODEL_DIR, so the model
# is never silently absent. Each entry is (policy file, requires the optional model).
PROFILES: dict[str, tuple[str, bool]] = {
    "strict": ("policy/policy-strict.yaml", False),
    "standard": ("policy/policy.yaml", False),
    "ml": ("policy/policy-strict.yaml", True),
}
DEFAULT_PROFILE = "strict"
# Policies a client of the standalone privacy API may select (GDS_API_POLICIES). Selecting one changes only the
# answer for the caller's own text; the gateway always enforces the stored policy.
API_POLICY_NAMES = ("active", "standard", "strict")


def parse_api_policies(value: str) -> tuple[str, ...]:
    names = tuple(item.strip().lower() for item in value.split(",") if item.strip())
    if not names or any(name not in API_POLICY_NAMES for name in names):
        raise ConfigError("GDS_API_POLICIES must list one or more of: " + ", ".join(API_POLICY_NAMES))
    return names


@dataclass(frozen=True)
class Settings:
    client_api_key: str
    admin_api_key: str
    bind_host: str = "127.0.0.1"
    bind_port: int = 8080
    db_path: Path = REPO_ROOT / "data" / "gds.sqlite3"
    profile: str = DEFAULT_PROFILE
    policy_path: Path = REPO_ROOT / "policy" / "policy-strict.yaml"
    export_dir: Path = REPO_ROOT / "data" / "exports"
    eval_dataset_path: Path = REPO_ROOT / "eval" / "datasets" / "synthetic_v1.jsonl"
    eval_manifest_path: Path = REPO_ROOT / "eval" / "datasets" / "MANIFEST.json"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    provider_timeout_s: float = 30.0
    max_provider_reply_bytes: int = 512_000
    max_body_bytes: int = 256_000
    rate_limit_per_minute: int = 120  # per client key; refused with 429 above this
    ner_model_dir: str | None = None  # optional alternative NER model; off unless set (gds/ner_model.py)
    provider_allowed_hosts: frozenset[str] = frozenset()
    demo_mode: bool = False  # restricted public demonstration; see gds/demo.py
    api_policies: tuple[str, ...] = API_POLICY_NAMES

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        env = dict(os.environ if env is None else env)
        client_key = env.get("GDS_CLIENT_API_KEY", "")
        admin_key = env.get("GDS_ADMIN_API_KEY", "")
        for name, value in (("GDS_CLIENT_API_KEY", client_key), ("GDS_ADMIN_API_KEY", admin_key)):
            if len(value) < MIN_KEY_LENGTH:
                raise ConfigError(f"{name} must be set and at least {MIN_KEY_LENGTH} characters long")
        if client_key == admin_key:
            raise ConfigError("client and admin keys must be different")

        if env.get("GDS_ALLOW_PRIVATE_PROVIDER_HOSTS", "0") == "1":
            # Replaced by GDS_PROVIDER_ALLOWED_HOSTS. Refused rather than silently ignored, so an old config fails.
            raise ConfigError("GDS_ALLOW_PRIVATE_PROVIDER_HOSTS was removed; use GDS_PROVIDER_ALLOWED_HOSTS")
        allowed_hosts = parse_allowed_hosts(env.get("GDS_PROVIDER_ALLOWED_HOSTS", ""))
        ollama_url = validate_provider_url(env.get("GDS_OLLAMA_BASE_URL", "http://127.0.0.1:11434"), allowed_hosts)
        profile = env.get("GDS_PROFILE", DEFAULT_PROFILE).strip() or DEFAULT_PROFILE
        if profile not in PROFILES:
            raise ConfigError("GDS_PROFILE must be one of: " + ", ".join(PROFILES))
        policy_file, needs_model = PROFILES[profile]
        ner_model_dir = env.get("GDS_NER_MODEL_DIR") or None
        if needs_model and ner_model_dir is None:
            raise ConfigError("GDS_PROFILE=ml requires GDS_NER_MODEL_DIR; the optional model is not optional for this profile")
        if ner_model_dir is not None and not needs_model:
            raise ConfigError("GDS_NER_MODEL_DIR is set but GDS_PROFILE is not ml; set GDS_PROFILE=ml to use the model")
        base = cls(client_api_key=client_key, admin_api_key=admin_key)
        return cls(
            client_api_key=client_key,
            admin_api_key=admin_key,
            bind_host=env.get("GDS_BIND", "127.0.0.1"),
            bind_port=int(env.get("GDS_PORT", "8080")),
            db_path=Path(env.get("GDS_DB_PATH", str(base.db_path))),
            profile=profile,
            policy_path=Path(env.get("GDS_POLICY_PATH", str(REPO_ROOT / policy_file))),
            export_dir=Path(env.get("GDS_EXPORT_DIR", str(base.export_dir))),
            ollama_base_url=ollama_url,
            ollama_model=env.get("GDS_OLLAMA_MODEL", base.ollama_model),
            provider_allowed_hosts=allowed_hosts,
            rate_limit_per_minute=int(env.get("GDS_RATE_LIMIT_PER_MINUTE", "120")),
            ner_model_dir=ner_model_dir,
            demo_mode=env.get("GDS_DEMO_MODE", "0") == "1",
            api_policies=parse_api_policies(env.get("GDS_API_POLICIES", ",".join(API_POLICY_NAMES))),
        )
