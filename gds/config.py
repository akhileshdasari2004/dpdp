"""Settings loaded from environment variables. Fails closed on missing or weak keys."""

from __future__ import annotations

import ipaddress
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
MIN_KEY_LENGTH = 32
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class ConfigError(RuntimeError):
    """Raised when configuration is missing or unsafe. Never includes key values."""


def validate_provider_url(url: str, allow_private: bool) -> str:
    """Only http(s) URLs. Hosts must be local unless the operator explicitly allows private ranges."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError("provider URL must be an http(s) URL with a host")
    host = parsed.hostname.lower()
    if host in LOCAL_HOSTS:
        return url
    if allow_private:
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback:
                return url
        except ValueError:
            return url  # a DNS name inside the operator's own network
    raise ConfigError("provider host must be local unless GDS_ALLOW_PRIVATE_PROVIDER_HOSTS=1")


@dataclass(frozen=True)
class Settings:
    client_api_key: str
    admin_api_key: str
    bind_host: str = "127.0.0.1"
    bind_port: int = 8080
    db_path: Path = REPO_ROOT / "data" / "gds.sqlite3"
    policy_path: Path = REPO_ROOT / "policy" / "policy.yaml"
    export_dir: Path = REPO_ROOT / "data" / "exports"
    eval_dataset_path: Path = REPO_ROOT / "eval" / "datasets" / "synthetic_v1.jsonl"
    eval_manifest_path: Path = REPO_ROOT / "eval" / "datasets" / "MANIFEST.json"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    provider_timeout_s: float = 30.0
    max_provider_reply_bytes: int = 512_000
    max_body_bytes: int = 256_000
    allow_private_provider_hosts: bool = False
    demo_mode: bool = False  # restricted public demonstration; see gds/demo.py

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

        allow_private = env.get("GDS_ALLOW_PRIVATE_PROVIDER_HOSTS", "0") == "1"
        ollama_url = validate_provider_url(
            env.get("GDS_OLLAMA_BASE_URL", "http://127.0.0.1:11434"), allow_private
        )
        base = cls(client_api_key=client_key, admin_api_key=admin_key)
        return cls(
            client_api_key=client_key,
            admin_api_key=admin_key,
            bind_host=env.get("GDS_BIND", "127.0.0.1"),
            bind_port=int(env.get("GDS_PORT", "8080")),
            db_path=Path(env.get("GDS_DB_PATH", str(base.db_path))),
            policy_path=Path(env.get("GDS_POLICY_PATH", str(base.policy_path))),
            export_dir=Path(env.get("GDS_EXPORT_DIR", str(base.export_dir))),
            ollama_base_url=ollama_url,
            ollama_model=env.get("GDS_OLLAMA_MODEL", base.ollama_model),
            allow_private_provider_hosts=allow_private,
            demo_mode=env.get("GDS_DEMO_MODE", "0") == "1",
        )
