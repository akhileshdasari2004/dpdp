"""Python client for a self-hosted GDPR Shield server.

    from gdpr_shield import GDPRShield

    with GDPRShield() as shield:  # key from GDS_CLIENT_API_KEY, server on http://127.0.0.1:8080
        print(shield.redact("Write to anna@example.org").redacted_text)
"""

from .client import DEFAULT_BASE_URL, GDPRShield
from .errors import (
    APIError,
    AuthenticationError,
    BlockedByPolicyError,
    ConfigurationError,
    GDPRShieldError,
    RateLimitError,
    RequestTimeoutError,
    ResponseError,
    ServiceUnavailableError,
    TransportError,
    ValidationError,
)
from .models import (
    BatchItem,
    BatchItemResult,
    BatchResult,
    Capabilities,
    ChatResult,
    CheckResult,
    DetectResult,
    Entity,
    Limits,
    PolicyRef,
    RedactResult,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_BASE_URL", "GDPRShield",
    "APIError", "AuthenticationError", "BlockedByPolicyError", "ConfigurationError", "GDPRShieldError",
    "RateLimitError", "RequestTimeoutError", "ResponseError", "ServiceUnavailableError", "TransportError",
    "ValidationError",
    "BatchItem", "BatchItemResult", "BatchResult", "Capabilities", "ChatResult", "CheckResult", "DetectResult",
    "Entity", "Limits", "PolicyRef", "RedactResult",
]
