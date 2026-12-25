"""
Context Cleaning & Chunking (Spec 04 §7.2, §7.3)
=================================================

Provides deterministic cleaning and token-bounded chunking:
- clean_for_index: strips replies, signatures, redacts sensitive secrets (cards, tokens, keys).
- chunk_text: paragraph-aware splitting with ~800 tokens (3200 chars) target and 100 tokens (400 chars) overlap.
- hash_content: SHA-256 deduplication hashing.
"""

import re
import hashlib
from typing import List
from app.ai.redaction import redact_secrets, clean_email_body

GMAIL_CONTEXT_MAX_CHARS = 3000
TARGET_CHUNK_CHARS = 3200    # ~800 tokens
OVERLAP_CHARS = 400          # ~100 tokens


def clean_for_index(text: str, max_chars: int = GMAIL_CONTEXT_MAX_CHARS) -> str:
    """
    Cleans raw email/platform content before indexing:
    - Strips quoted reply chains and signatures.
    - Redacts sensitive credentials (cards, tokens, passwords, private keys).
    - Normalizes whitespace and bounds length.
    """
    if not text:
        return ""

    # 1. Strip reply blocks and signatures
    cleaned = clean_email_body(text)

    # 2. Redact sensitive credentials
    redacted, _ = redact_secrets(cleaned)

    # 3. Collapse excessive whitespace
    collapsed = re.sub(r"\n{3,}", "\n\n", redacted)
    collapsed = re.sub(r"[ \t]{2,}", " ", collapsed).strip()

    # 4. Cap length (keeping beginning for structured context)
    if len(collapsed) > max_chars:
        collapsed = collapsed[:max_chars].rsplit(" ", 1)[0]

    return collapsed


def chunk_text(text: str, target_chars: int = TARGET_CHUNK_CHARS, overlap_chars: int = OVERLAP_CHARS) -> List[str]:
    """
    Splits text into chunks prioritizing paragraph and sentence boundaries.
    Target: ~800 tokens (~3200 chars) with ~100 tokens (~400 chars) overlap.
    """
    if not text or not text.strip():
        return []

    if len(text) <= target_chars:
        return [text.strip()]

    # Split by double newlines (paragraphs)
    paragraphs = re.split(r"\n\s*\n", text)
    chunks = []
    current_chunk: list[str] = []
    current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # If a single paragraph is larger than target, split by sentences
        if len(para) > target_chars:
            sentences = re.split(r"(?<=[.!?])\s+", para)
            for sent in sentences:
                sent = sent.strip()
                if not sent:
                    continue
                if current_len + len(sent) > target_chars and current_chunk:
                    chunk_str = " ".join(current_chunk)
                    chunks.append(chunk_str)
                    # Keep overlap from the end
                    overlap_tokens = chunk_str[-overlap_chars:] if len(chunk_str) > overlap_chars else ""
                    current_chunk = [overlap_tokens, sent] if overlap_tokens else [sent]
                    current_len = sum(len(s) for s in current_chunk)
                else:
                    current_chunk.append(sent)
                    current_len += len(sent)
        else:
            if current_len + len(para) > target_chars and current_chunk:
                chunk_str = "\n\n".join(current_chunk)
                chunks.append(chunk_str)
                overlap_text = chunk_str[-overlap_chars:] if len(chunk_str) > overlap_chars else ""
                current_chunk = [overlap_text, para] if overlap_text else [para]
                current_len = sum(len(p) for p in current_chunk)
            else:
                current_chunk.append(para)
                current_len += len(para)

    if current_chunk:
        chunk_str = "\n\n".join([c for c in current_chunk if c.strip()])
        if chunk_str.strip():
            chunks.append(chunk_str.strip())

    return chunks if chunks else [text[:target_chars]]


def hash_content(text: str) -> str:
    """Computes SHA-256 hash of content string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
