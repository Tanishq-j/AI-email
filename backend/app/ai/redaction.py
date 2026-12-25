"""
Data Minimization and Redaction for LLM Inputs (Spec 03b §7)
=============================================================

Pre-processes email content before passing it to any external LLM provider:
- Truncates to LLM_MAX_INPUT_CHARS (default 6000), preferring newest content.
- Strips quoted email reply chains and standard mobile/email signatures.
- Redacts sensitive secrets: Luhn-validated credit cards, private keys,
  Bearer tokens, Slack tokens, and cleartext passwords.
- Preserves sender names, addresses, and subject lines needed for understanding.
- Logs only redaction counts, never redacted secrets or raw content.
"""

import os
import re
import logging
from typing import Tuple

logger = logging.getLogger("maileo.ai.redaction")

LLM_MAX_INPUT_CHARS = int((os.getenv("LLM_MAX_INPUT_CHARS") or "6000"))

# Regex patterns for secret detection
RE_PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+PRIVATE KEY-----")
RE_BEARER_TOKEN = re.compile(r"\bBearer\s+[A-Za-z0-9\-_\.=]{16,}\b", re.IGNORECASE)
RE_SLACK_TOKEN = re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b")
RE_GENERIC_KEY = re.compile(r"\b(gsk_|sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{35})\b")
RE_PASSWORD_LINE = re.compile(r"(?i)\bpassword\s*[:=]\s*\S+")
RE_CARD_CANDIDATE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")

# Regex patterns for replies and signatures
RE_QUOTED_LINE = re.compile(r"^\s*>.*$", re.MULTILINE)
RE_ORIGINAL_MSG = re.compile(r"(?im)(?:^-{2,}\s*(?:original|forwarded) message\s*-{2,}|^on\s+[^\n]+wrote\s*:|^from:\s*[^\n]+\r?\nsent:\s*[^\n]+)")
RE_SIGNATURE = re.compile(
    r"(?i)(?:^--\s*$|sent from my (?:iphone|galaxy|ipad|mobile)|get outlook for (?:ios|android)).*$",
    re.MULTILINE | re.DOTALL
)


def luhn_checksum_valid(number_str: str) -> bool:
    """Validate numeric string using Luhn checksum algorithm."""
    digits = [int(c) for c in number_str if c.isdigit()]
    if len(digits) < 13 or len(digits) > 19:
        return False
    checksum = 0
    reverse_digits = digits[::-1]
    for i, d in enumerate(reverse_digits):
        if i % 2 == 1:
            doubled = d * 2
            checksum += doubled - 9 if doubled > 9 else doubled
        else:
            checksum += d
    return checksum % 10 == 0


def redact_secrets(text: str) -> Tuple[str, int]:
    """Redact sensitive credentials, API keys, and credit cards from text."""
    redaction_count = 0

    # 1. Private keys
    matches = len(RE_PRIVATE_KEY.findall(text))
    if matches:
        redaction_count += matches
        text = RE_PRIVATE_KEY.sub("[REDACTED_PRIVATE_KEY]", text)

    # 2. Bearer tokens
    matches = len(RE_BEARER_TOKEN.findall(text))
    if matches:
        redaction_count += matches
        text = RE_BEARER_TOKEN.sub("Bearer [REDACTED_TOKEN]", text)

    # 3. Slack tokens
    matches = len(RE_SLACK_TOKEN.findall(text))
    if matches:
        redaction_count += matches
        text = RE_SLACK_TOKEN.sub("[REDACTED_SLACK_TOKEN]", text)

    # 4. Generic API keys
    matches = len(RE_GENERIC_KEY.findall(text))
    if matches:
        redaction_count += matches
        text = RE_GENERIC_KEY.sub("[REDACTED_API_KEY]", text)

    # 5. Password lines
    matches = len(RE_PASSWORD_LINE.findall(text))
    if matches:
        redaction_count += matches
        text = RE_PASSWORD_LINE.sub("password: [REDACTED]", text)

    # 6. Luhn-validated credit card numbers
    def _replace_card(match):
        raw = match.group(0)
        digits_only = re.sub(r"\D", "", raw)
        if luhn_checksum_valid(digits_only):
            nonlocal redaction_count
            redaction_count += 1
            return "[REDACTED_CARD]"
        return raw

    text = RE_CARD_CANDIDATE.sub(_replace_card, text)
    return text, redaction_count


def clean_email_body(text: str) -> str:
    """Strip quoted reply chains and standard email/mobile signatures."""
    if not text:
        return ""

    # Strip quoted reply lines
    cleaned = RE_QUOTED_LINE.sub("", text)

    # Strip trailing "Original Message" blocks if present (never wipe from index 0)
    orig_match = RE_ORIGINAL_MSG.search(cleaned)
    if orig_match and orig_match.start() > 0:
        cleaned = cleaned[:orig_match.start()]

    # Strip signature markers
    sig_match = RE_SIGNATURE.search(cleaned)
    if sig_match and sig_match.start() >= 0:
        cleaned = cleaned[:sig_match.start()]

    return cleaned.strip()


def redact_for_llm(text: str, max_chars: int = LLM_MAX_INPUT_CHARS) -> str:
    """
    Minimizes and sanitizes text for external LLM input:
    - Cleans reply history and signatures.
    - Redacts API keys, credit cards, passwords, private keys.
    - Bounds input length to max_chars, keeping the newest portion if truncated.
    """
    if not text:
        return ""

    # 1. Clean email body structure
    cleaned = clean_email_body(text)

    # 2. Redact credentials and cards
    redacted, count = redact_secrets(cleaned)
    if count > 0:
        logger.debug(f"[REDACTION] Redacted {count} sensitive item(s) from LLM input.")

    # 3. Truncate to max_chars, keeping newest content
    if len(redacted) > max_chars:
        logger.debug(f"[REDACTION] Truncating input from {len(redacted)} to {max_chars} chars.")
        redacted = "[TRUNCATED_TO_6000_CHARS]\n" + redacted[-max_chars:]

    return redacted
