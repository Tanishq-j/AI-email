"""
Generate and send unique, non-repeating software-company work emails
across multiple projects and criticality levels to DEMO_GMAIL_ADDRESS.
"""
import argparse
import json
import os
import pathlib
import random
import smtplib
import uuid
from email.message import EmailMessage

import httpx
from dotenv import load_dotenv

PROJECTS = ["Phoenix API", "Orion Mobile", "Billing-V2", "Auth-SSO", "K8s-Infra", "Analytics-Core"]
PERSONAS = [
    ("Priya Nair (SRE On-Call)", "priya.sre@acme-software.example"),
    ("Marcus Vance (VP Engineering)", "marcus.vp@acme-software.example"),
    ("Elena Rostova (Product Manager)", "elena.pm@acme-software.example"),
    ("Devon Brooks (QA Lead)", "devon.qa@acme-software.example"),
    ("Hannah Kim (Customer Success)", "hannah.cs@acme-software.example"),
    ("Samir Patel (Platform Architect)", "samir.arch@acme-software.example"),
]
CRITICALITIES = [
    ("critical", "P0 production incident, data-loss risk, or security vulnerability requiring immediate action"),
    ("high", "urgent release blocker, enterprise customer escalation, or failing CI gate due today"),
    ("medium", "sprint planning, design review, PR feedback, or meeting scheduling request for this week"),
    ("low", "FYI status digest, dependency update notice, or optional team knowledge-share"),
]
STATE_FILE = pathlib.Path(__file__).with_name(".sent_demo_emails.json")


def _load_seen() -> list[str]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _save_seen(seen: list[str]) -> None:
    STATE_FILE.write_text(json.dumps(seen[-500:], indent=2), encoding="utf-8")


def _generate_email(project: str, persona_name: str, level: str, level_desc: str, seen_subjects: list[str], groq_key: str) -> tuple[str, str]:
    nonce = uuid.uuid4().hex[:6]
    if groq_key:
        prompt = (
            f"Write one realistic internal software-company email to an engineer.\n"
            f"Project: {project}\nSender: {persona_name}\nCriticality: {level} ({level_desc})\n"
            f"Avoid repeating these recent subjects: {seen_subjects[-15:]}\n"
            f'Return strict JSON only: {{"subject": "...", "body": "..."}}'
        )
        try:
            r = httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={
                    "model": (os.getenv("GROQ_MODEL") or "qwen/qwen3.8-27b"),
                    "messages": [{"role": "user", "content": prompt}],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.9,
                },
                timeout=20.0,
            )
            if r.status_code == 200:
                data = json.loads(r.json()["choices"][0]["message"]["content"])
                subj = str(data.get("subject", "")).strip()
                body = str(data.get("body", "")).strip()
                if subj and body and subj not in seen_subjects:
                    return subj, body
        except Exception:
            pass

    subj = f"[{level.upper()}] {project}: Action item #{nonce}"
    body = (
        f"Hi,\n\n[{level.upper()}] Update from {persona_name} regarding {project} (ref {nonce}).\n"
        f"Context: {level_desc}.\nPlease review and reply with your status.\n\nBest,\n{persona_name}"
    )
    return subj, body


def main() -> None:
    load_dotenv(".env")
    parser = argparse.ArgumentParser(description="Send unique simulated software-company work emails to DEMO_GMAIL_ADDRESS.")
    parser.add_argument("--count", type=int, default=4, help="Number of emails to send (default: 4, one per criticality level).")
    parser.add_argument("--dry-run", action="store_true", help="Generate emails without sending via SMTP.")
    args = parser.parse_args()

    target = os.getenv("DEMO_GMAIL_ADDRESS", "")
    app_pw = os.getenv("DEMO_GMAIL_APP_PASSWORD", "")
    groq_key = os.getenv("GROQ_API_KEY", "")
    if not target or (not app_pw and not args.dry_run):
        raise SystemExit("DEMO_GMAIL_ADDRESS and DEMO_GMAIL_APP_PASSWORD must be set in .env")

    seen = _load_seen()
    smtp = None
    if not args.dry_run:
        smtp = smtplib.SMTP("smtp.gmail.com", 587, timeout=20)
        smtp.starttls()
        smtp.login(target, app_pw)

    try:
        for i in range(args.count):
            level, level_desc = CRITICALITIES[i % len(CRITICALITIES)]
            project = random.choice(PROJECTS)
            persona_name, persona_email = random.choice(PERSONAS)
            subj, body = _generate_email(project, persona_name, level, level_desc, seen, groq_key)
            seen.append(subj)

            if args.dry_run:
                print(f"[DRY-RUN] {level.upper():8s} | {project:14s} | {persona_email} | {subj}")
                continue

            msg = EmailMessage()
            msg["To"] = target
            msg["From"] = f"{persona_name} <{target}>"
            msg["Reply-To"] = persona_email
            msg["X-Maileo-Demo-Sender"] = f"{persona_name} <{persona_email}>"
            msg["Subject"] = subj
            msg.set_content(body)
            smtp.send_message(msg)
            print(f"[SENT] {level.upper():8s} | {project:14s} | {persona_email} | {subj}")
    finally:
        if smtp:
            smtp.quit()
        _save_seen(seen)


if __name__ == "__main__":
    main()
