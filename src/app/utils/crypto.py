"""Pure cryptographic helpers: password hashing, token hashing and secret sealing."""

import base64
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken

from app.config.settings import get_settings

_hasher = PasswordHasher()


def hash_password(raw_password: str) -> str:
    return _hasher.hash(raw_password)


def verify_password(raw_password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, raw_password)
    except (VerifyMismatchError, VerificationError):
        return False


def hash_token(raw: str) -> str:
    """SHA-256 of an opaque token; only the digest is persisted."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def new_refresh_token() -> tuple[str, str]:
    """Returns the opaque refresh token handed to the client and its stored hash."""
    raw = secrets.token_urlsafe(48)
    return raw, hash_token(raw)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def checksum_of_text(value: str) -> str:
    return sha256_hex(value.encode("utf-8"))


def _secret_cipher() -> Fernet:
    """Build the credential cipher from the dedicated key or a derived one.

    ``PROVIDER_CREDENTIAL_KEY`` is the production path: an operator-supplied
    Fernet key injected through the secret channel. Without it the cipher derives
    a stable key from ``SECRET_KEY`` with a fixed purpose label, so a local
    checkout works without extra setup while still never storing plaintext keys.
    """
    key = get_settings().provider_credential_key.strip()
    if key:
        try:
            return Fernet(key.encode("utf-8"))
        except (ValueError, TypeError) as error:
            raise RuntimeError(
                "PROVIDER_CREDENTIAL_KEY must be a 32-byte urlsafe base64 Fernet key"
            ) from error
    derived = hmac.new(
        get_settings().secret_key.encode("utf-8"),
        b"short-play/provider-credential-v1",
        hashlib.sha256,
    ).digest()
    return Fernet(_b64(derived))


def _b64(raw: bytes) -> bytes:
    return base64.urlsafe_b64encode(raw)


def encrypt_secret(raw_value: str) -> str:
    """Seal a provider API key for storage; returns a Fernet token string."""
    if not raw_value:
        return ""
    return _secret_cipher().encrypt(raw_value.encode("utf-8")).decode("utf-8")


def decrypt_secret(token: str) -> str:
    """Reveal a sealed provider API key; only provider adapters may call this."""
    if not token:
        return ""
    try:
        return _secret_cipher().decrypt(token.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError) as error:
        raise ValueError("Provider credential cannot be decrypted") from error


def mask_secret(raw_value: str, *, head: int = 3, tail: int = 4) -> str:
    """Return the only form of a credential the API may expose."""
    value = raw_value.strip()
    if not value:
        return ""
    if len(value) <= head + tail:
        return "•" * len(value)
    return f"{value[:head]}{'•' * 6}{value[-tail:]}"
