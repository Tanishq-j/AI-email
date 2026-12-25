"""
Encryption & Key Rotation Engine (Spec 01, Spec 02 §9.1, Spec 05 §4)
=====================================================================

Provides authenticated symmetric encryption (AES-128-CBC + HMAC-SHA256)
via Fernet and MultiFernet for OAuth tokens, context chunks, and user message content.

Spec 05 Content Format:
enc:v1:<key_id>:<fernet_token>

Key Rotation Support:
- TOKEN_ENCRYPTION_KEYS: Comma-separated list of Fernet keys. First is current.
- Key ID: First 8 hex characters of SHA-256(key_bytes).
- Legacy unprefixed content returned as plaintext during rollout.
- MultiFernet fallback decrypts across all historical keys.
"""

import os
import hashlib
from typing import Optional, Union, List, Tuple
from cryptography.fernet import Fernet, MultiFernet, InvalidToken
from dotenv import load_dotenv

load_dotenv()

_DEFAULT_DEV_KEY = b"2-aW8Y_w3kU4oR7fNqZ4J0eF5xL8vM1pQ6yC3tE9wA4="


def get_keys() -> List[Tuple[str, bytes]]:
    """
    Returns list of (key_id, key_bytes) from TOKEN_ENCRYPTION_KEYS or TOKEN_ENCRYPTION_KEY.
    First key is current.
    """
    keys_str = os.getenv("TOKEN_ENCRYPTION_KEYS") or os.getenv("TOKEN_ENCRYPTION_KEY")
    if not keys_str:
        k = _DEFAULT_DEV_KEY
        kid = hashlib.sha256(k).hexdigest()[:8]
        return [(kid, k)]

    result = []
    for raw in keys_str.split(","):
        k = raw.strip().encode("utf-8")
        if k:
            kid = hashlib.sha256(k).hexdigest()[:8]
            result.append((kid, k))
    return result if result else [(hashlib.sha256(_DEFAULT_DEV_KEY).hexdigest()[:8], _DEFAULT_DEV_KEY)]


def get_multi_fernet() -> Tuple[str, MultiFernet]:
    """Returns (current_key_id, MultiFernet_instance)."""
    keys = get_keys()
    primary_kid = keys[0][0]
    fernets = [Fernet(k[1]) for k in keys]
    return primary_kid, MultiFernet(fernets)


def get_fernet() -> Fernet:
    """Return primary Fernet cipher instance for backwards compatibility."""
    keys = get_keys()
    return Fernet(keys[0][1])


# ── Token Encryption (Spec 02) ────────────────────────────────────────────────

def encrypt_token(plaintext: Optional[str]) -> Optional[bytes]:
    """Encrypt a plaintext token string into bytes."""
    if not plaintext:
        return None
    _, mf = get_multi_fernet()
    return mf.encrypt(plaintext.encode("utf-8"))


def decrypt_token(ciphertext: Optional[Union[bytes, str, memoryview]]) -> Optional[str]:
    """Decrypt token bytes or string into plaintext string using MultiFernet."""
    if not ciphertext:
        return None
    _, mf = get_multi_fernet()
    if isinstance(ciphertext, memoryview):
        raw_bytes = bytes(ciphertext)
    elif isinstance(ciphertext, str):
        if ciphertext.startswith("\\x"):
            try:
                raw_bytes = bytes.fromhex(ciphertext[2:])
            except Exception:
                raw_bytes = ciphertext.encode("utf-8")
        else:
            raw_bytes = ciphertext.encode("utf-8")
    else:
        raw_bytes = ciphertext
    return mf.decrypt(raw_bytes).decode("utf-8")


# ── Free-Text Content Encryption (Spec 05 §4) ─────────────────────────────────

def encrypt_content(text: Optional[str]) -> Optional[str]:
    """
    Encrypts free-text content into Spec 05 format:
    enc:v1:<key_id>:<fernet_token>
    """
    if text is None:
        return None
    if not text:
        return ""
    kid, mf = get_multi_fernet()
    token = mf.encrypt(text.encode("utf-8")).decode("utf-8")
    return f"enc:v1:{kid}:{token}"


def decrypt_content(val: Optional[str]) -> Optional[str]:
    """
    Decrypts content string.
    If unprefixed, treats as legacy plaintext and returns as-is.
    If prefixed with enc:v1:<key_id>:<token>, decrypts with MultiFernet.
    Fails closed on corrupted/invalid decryption.
    """
    if val is None:
        return None
    if not isinstance(val, str):
        val = str(val)
    if not val.startswith("enc:v1:"):
        return val  # legacy plaintext safe rollout
    parts = val.split(":", 3)
    if len(parts) < 4:
        raise ValueError("Corrupted encrypted content format")
    _, version, kid, token = parts
    _, mf = get_multi_fernet()
    try:
        decrypted_bytes = mf.decrypt(token.encode("utf-8"))
        return decrypted_bytes.decode("utf-8")
    except Exception as e:
        raise ValueError(f"Content decryption failed: {e}")


def get_current_key_id() -> str:
    """Returns the 8-character ID of the active encryption key."""
    kid, _ = get_multi_fernet()
    return kid
