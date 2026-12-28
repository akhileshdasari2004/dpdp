import pytest

from gds.config import ConfigError, Settings, validate_provider_url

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
        validate_provider_url("http://10.0.0.5:11434", allow_private=False)
    assert validate_provider_url("http://10.0.0.5:11434", allow_private=True)
    assert validate_provider_url("http://127.0.0.1:11434", allow_private=False)


def test_provider_url_scheme_is_restricted():
    with pytest.raises(ConfigError):
        validate_provider_url("file:///etc/passwd", allow_private=True)
