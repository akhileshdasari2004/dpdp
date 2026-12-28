import pytest

from gds.config import ConfigError, Settings, parse_allowed_hosts, validate_provider_url

GOOD = {"GDS_CLIENT_API_KEY": "c" * 32, "GDS_ADMIN_API_KEY": "a" * 32}


def test_default_bind_is_localhost():  # AC-API-05
    settings = Settings.from_env(GOOD)
    assert settings.bind_host == "127.0.0.1"


def test_missing_or_short_keys_fail_closed():
    with pytest.raises(ConfigError):
        Settings.from_env({"GDS_CLIENT_API_KEY": "c" * 32})
    with pytest.raises(ConfigError):
        Settings.from_env({"GDS_CLIENT_API_KEY": "short", "GDS_ADMIN_API_KEY": "a" * 32})


def test_client_and_admin_keys_must_differ():
    with pytest.raises(ConfigError):
        Settings.from_env({"GDS_CLIENT_API_KEY": "x" * 40, "GDS_ADMIN_API_KEY": "x" * 40})


def test_provider_host_must_be_local_by_default():
    with pytest.raises(ConfigError):
        validate_provider_url("http://10.0.0.5:11434")
    with pytest.raises(ConfigError):
        validate_provider_url("https://models.example.org")
    assert validate_provider_url("http://127.0.0.1:11434")
    assert validate_provider_url("http://localhost:11434")


def test_listed_host_is_allowed_only_over_https():
    allowed = parse_allowed_hosts("models.example.org, 10.0.0.5")
    assert validate_provider_url("https://models.example.org/api", allowed)
    with pytest.raises(ConfigError):
        validate_provider_url("http://models.example.org", allowed)  # listed, but clear text
    with pytest.raises(ConfigError):
        validate_provider_url("https://evil.example.net", allowed)  # not listed


def test_dns_name_is_not_allowed_by_pattern():
    # The old rule accepted any DNS name when private hosts were allowed. That path is gone.
    with pytest.raises(ConfigError):
        validate_provider_url("https://ollama.internal.example", frozenset())


def test_userinfo_in_provider_url_is_refused():
    with pytest.raises(ConfigError):
        validate_provider_url("http://user:pass@127.0.0.1:11434")


def test_wildcards_and_paths_in_allow_list_are_refused():
    with pytest.raises(ConfigError):
        parse_allowed_hosts("*.example.org")
    with pytest.raises(ConfigError):
        parse_allowed_hosts("https://example.org")


def test_old_private_host_flag_fails_closed():
    with pytest.raises(ConfigError):
        Settings.from_env({**GOOD, "GDS_ALLOW_PRIVATE_PROVIDER_HOSTS": "1"})


def test_provider_url_scheme_is_restricted():
    with pytest.raises(ConfigError):
        validate_provider_url("file:///etc/passwd")
