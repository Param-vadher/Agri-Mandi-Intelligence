"""Password hashing, token utilities, outbound URL validation, and export sanitization."""

from datetime import datetime, timezone
import hashlib
import ipaddress
import re
import secrets
import socket
from typing import Iterable, Optional
from urllib.parse import urlparse

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError

from app.core.exceptions import UnsafeOutboundURLError


# Argon2id configuration (OWASP-aligned parameters suitable for 8GB RAM laptops)
_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)

APPROVED_DATA_SOURCE_HOSTS = frozenset(
    {
        "agmarknet.gov.in",
        "www.agmarknet.gov.in",
        "api.data.gov.in",
        "www.data.gov.in",
        "data.gov.in",
        "api.ceda.ashoka.edu.in",
        "agmarknet.ceda.ashoka.edu.in",
        "www.enam.gov.in",
        "enam.gov.in",
        "router.project-osrm.org",
        "apmcrajkot.com",
        "www.apmcrajkot.com",
        "apmcgondal.com",
        "www.apmcgondal.com",
        "apmcunjha.com",
        "www.apmcunjha.com",
    }
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def hash_password(password: str) -> str:
    """Hash a password or passphrase with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify plaintext password against stored Argon2id hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return _password_hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return True if stored hash parameters should be upgraded."""
    try:
        return _password_hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


def validate_password_strength(password: str, min_length: int = 8) -> tuple[bool, str]:
    """Validate password length and complexity; allows long passphrases."""
    if len(password) < min_length:
        return False, f"Password must be at least {min_length} characters long."
    if len(password) > 128:
        return False, "Password must not exceed 128 characters."
    if len(password) >= 14:
        # Passphrases >= 14 chars are strong even without special-char rules
        unique_chars = len(set(password))
        if unique_chars < 5:
            return False, "Passphrase is too repetitive."
        return True, "Strong passphrase"

    has_upper = bool(re.search(r"[A-Z]", password))
    has_lower = bool(re.search(r"[a-z]", password))
    has_digit = bool(re.search(r"\d", password))
    if not (has_upper and has_lower and has_digit):
        return (
            False,
            "Passwords shorter than 14 characters must include uppercase, lowercase, and numeric characters.",
        )
    return True, "Valid password"


def generate_secure_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Hash a session or reset token using SHA-256 before database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def is_safe_redirect_url(target: Optional[str]) -> bool:
    """Allow only relative application paths for redirects."""
    if not target:
        return False
    cleaned = target.strip()
    if "\\" in cleaned or cleaned.startswith("//"):
        return False
    parsed = urlparse(cleaned)
    if parsed.scheme or parsed.netloc:
        return False
    return cleaned.startswith("/")


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_outbound_url(
    url: str,
    allowed_hosts: Optional[Iterable[str]] = APPROVED_DATA_SOURCE_HOSTS,
    resolve_dns: bool = False,
) -> str:
    """Validate that an outbound URL uses HTTPS/HTTP, approved hosts, and non-internal IPs."""
    if not url or not isinstance(url, str):
        raise UnsafeOutboundURLError("URL must be a non-empty string.")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in {"https", "http"}:
        raise UnsafeOutboundURLError("Only HTTP and HTTPS protocols are allowed.")
    if parsed.username or parsed.password:
        raise UnsafeOutboundURLError("Embedded credentials in URLs are not permitted.")
    hostname = (parsed.hostname or "").lower().strip(".")
    if not hostname:
        raise UnsafeOutboundURLError("URL must contain a valid hostname.")
    if hostname in {"localhost", "127.0.0.1", "0.0.0.0", "::1"} or hostname.endswith(".local"):
        raise UnsafeOutboundURLError("Local or internal hostnames are blocked.")

    # Direct IP literal check
    try:
        ipaddress.ip_address(hostname)
        raise UnsafeOutboundURLError("Direct IP addresses are not permitted for external sources.")
    except ValueError:
        pass

    if allowed_hosts is not None:
        normalized_hosts = {h.lower() for h in allowed_hosts}
        if hostname not in normalized_hosts:
            raise UnsafeOutboundURLError(f"Host '{hostname}' is not in the approved data-source allowlist.")

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(hostname, parsed.port or 443, type=socket.SOCK_STREAM)
            for info in infos:
                ip_addr = info[4][0]
                if _is_disallowed_ip(ip_addr):
                    raise UnsafeOutboundURLError("Resolved IP address belongs to a restricted network.")
        except socket.gaierror as exc:
            raise UnsafeOutboundURLError(f"Could not resolve hostname '{hostname}'.") from exc

    return parsed.geturl()


def sanitize_spreadsheet_cell(value: object) -> object:
    """Prevent CSV/Excel formula injection (DDE/CSV injection)."""
    if isinstance(value, str) and value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def utcnow() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)
