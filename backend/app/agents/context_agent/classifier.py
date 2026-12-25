"""
Context Agent 3-Way Inbound Classifier (Phase 2 Part 1)
=======================================================

Classifies every inbound item into one of three mutually exclusive categories:
- legitimate_actionable: Real work (request, question, task, deadline, blocker,
  or ongoing substantive thread). ONLY this category may auto-create/map
  projects or extract tasks/schedule items.
- fyi_informational: Real but non-actionable (receipts, notifications, digests,
  calendar confirmations, single unreplied status updates with no request).
- spam_noise: Marketing, newsletters, cold outreach, promos, phishing-adjacent.
"""

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Literal, Optional

ContextCategory = Literal["legitimate_actionable", "fyi_informational", "spam_noise"]

_SPAM_MARKERS = (
    "unsubscribe",
    "opt out",
    "opt-out",
    "% off",
    "promo code",
    "discount code",
    "limited time offer",
    "limited-time offer",
    "act now",
    "last chance",
    "buy now",
    "shop now",
    "claim your",
    "free trial",
    "exclusive deal",
    "webinar invite",
    "register for our webinar",
    "sponsored",
    "advertisement",
    "special offer",
    "save big",
    "click here to verify your account",
    "account will be suspended",
    "win a ",
    "congratulations, you've been selected",
    "cold outreach",
    "quick 15-minute intro",
    "book a demo with us",
    "view in browser",
    "view this email in your browser",
    "manage your preferences",
    "manage email preferences",
    "update your preferences",
    "you are receiving this email because",
)

_AUTOMATED_SENDER_PREFIXES = (
    "noreply@",
    "no-reply@",
    "donotreply@",
    "do-not-reply@",
    "notifications@",
    "receipts@",
    "billing@",
    "newsletter@",
    "marketing@",
    "mailer-daemon@",
)

_FYI_MARKERS = (
    "receipt for your",
    "payment received",
    "invoice paid",
    "order confirmed",
    "shipping confirmation",
    "your package has shipped",
    "weekly digest",
    "daily digest",
    "monthly summary",
    "build succeeded",
    "pipeline passed",
    "invitation accepted",
    "accepted your invitation",
    "fyi",
    "for your information",
    "no action needed",
    "no action required",
    "just sharing",
    "status update:",
)

_ACTION_MARKERS = (
    "please ",
    "could you",
    "can you",
    "would you",
    "need you to",
    "need your ",
    "action required",
    "follow up",
    "follow-up",
    "let's schedule",
    "can we meet",
    "please review",
    "please approve",
    "please confirm",
    "please send",
    "please fix",
    "investigate",
    "deploy ",
    "deadline",
    "due by",
    "due on",
    "by eod",
    "by tomorrow",
    "by friday",
    "by monday",
    "asap",
    "blocker",
    "blocking",
    "outage",
    "server down",
    "production down",
    "incident",
    "urgent:",
    "hotfix",
    "todo:",
    "task:",
    "assigned to you",
)

_JIRA_KEY_RE = re.compile(r"\b[A-Z]{2,10}-\d+\b")


@dataclass
class ContextClassificationResult:
    category: ContextCategory
    confidence: float
    signals: List[str]
    reason: str


def classify_inbound_item(item: Dict[str, Any]) -> ContextClassificationResult:
    """
    Falsifiable, deterministic 3-way classifier for inbound items.

    Rule order:
    1. Spam/Noise gate: promo/newsletter/cold-outreach/phishing markers without
       an existing project/ticket reference or ongoing thread -> spam_noise.
    2. Automated/FYI gate: automated sender or receipt/digest/confirmation
       markers without an explicit question or imperative work request ->
       fyi_informational.
    3. Actionable signal check: explicit question ('?'), imperative/deadline/
       blocker marker, Jira key, or substantive ongoing thread (thread_length >= 2
       or is_reply) -> legitimate_actionable.
    4. Default rule: single unreplied item with no question/request/thread
       history defaults to fyi_informational (never auto-spawns a project).
    """
    sender = str(item.get("sender") or "").strip().lower()
    subject = str(item.get("subject") or "").strip()
    body = str(item.get("body") or "").strip()
    combined = f"{subject}\n{body}".lower()
    thread_length = int(item.get("thread_length") or 1)
    is_reply = bool(item.get("is_reply") or subject.lower().startswith(("re:", "fwd:")))
    has_jira_key = bool(_JIRA_KEY_RE.search(f"{subject} {body}"))

    signals: List[str] = []

    spam_hits = [m for m in _SPAM_MARKERS if m in combined]
    if spam_hits:
        signals.append(f"spam_markers:{','.join(spam_hits[:3])}")
    is_automated_sender = any(sender.startswith(p) for p in _AUTOMATED_SENDER_PREFIXES)
    if is_automated_sender:
        signals.append("automated_sender")

    # Rule 1: Spam/Noise gate (fake-urgency promos still caught here)
    if spam_hits and not (has_jira_key and thread_length >= 2):
        return ContextClassificationResult(
            category="spam_noise",
            confidence=0.92 if len(spam_hits) >= 2 else 0.85,
            signals=signals,
            reason="Matched spam/marketing/cold-outreach markers without substantive thread history",
        )

    if sender.startswith(("newsletter@", "marketing@")):
        signals.append("marketing_sender")
        return ContextClassificationResult(
            category="spam_noise",
            confidence=0.90,
            signals=signals,
            reason="Sender is a marketing/newsletter address",
        )

    # Collect actionable and FYI signals (ignore negated FYI phrases like "no action required" / "without incident")
    action_text = combined.replace("no action required", "").replace("no action needed", "").replace("without incident", "")
    action_hits = [m for m in _ACTION_MARKERS if m in action_text]
    has_question = "?" in body or "?" in subject
    fyi_hits = [m for m in _FYI_MARKERS if m in combined]

    if action_hits:
        signals.append(f"action_markers:{','.join(action_hits[:3])}")
    if has_question:
        signals.append("explicit_question")
    if has_jira_key:
        signals.append("jira_key")
    if thread_length >= 2 or is_reply:
        signals.append(f"thread_history:{thread_length}")
    if fyi_hits:
        signals.append(f"fyi_markers:{','.join(fyi_hits[:3])}")

    # Rule 2: Explicit FYI/automated notification without actionable work
    if (is_automated_sender or fyi_hits) and not action_hits and not has_question and not has_jira_key:
        return ContextClassificationResult(
            category="fyi_informational",
            confidence=0.88,
            signals=signals,
            reason="Automated/informational notification without explicit request or question",
        )

    # Rule 3: Legitimate actionable work
    if action_hits or has_question or has_jira_key or ((thread_length >= 2 or is_reply) and not fyi_hits):
        conf = 0.90 if (action_hits or has_jira_key) else 0.80
        return ContextClassificationResult(
            category="legitimate_actionable",
            confidence=conf,
            signals=signals,
            reason="Contains explicit request, question, ticket key, or ongoing work thread",
        )

    # Rule 4: Single unreplied item with no question/request defaults to FYI
    signals.append("default_single_unreplied_fyi")
    return ContextClassificationResult(
        category="fyi_informational",
        confidence=0.72,
        signals=signals,
        reason="Single unreplied message with no explicit request, question, or thread history",
    )
