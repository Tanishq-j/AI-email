"""
LLM Client Abstraction, Provider Chain, Circuit Breakers & Usage Logging (Spec 03b §4, §5, §6, §8)
===================================================================================================

Provides unified interface for all AI tasks in Maileo:
- Chains Groq -> Gemini -> Rule-based fallback.
- Enforces Gemini content gate (GEMINI_PAID_TERMS_CONFIRMED).
- Circuit breaker in Redis (5 failures in 60s -> opens for 120s).
- Atomic token bucket rate limits per provider.
- Schema validation with Pydantic and single repair retry.
- Audit usage logging to llm_usage table (identifiers and counts only, zero content).
"""

import os
import json
import time
import uuid
import random
import logging
from typing import Type, Optional, Dict, Any, List, Tuple
import httpx
from pydantic import BaseModel, ValidationError

from app.database import get_db_connection, get_redis_client
from app.ai.redaction import redact_for_llm

logger = logging.getLogger("maileo.ai.client")

# Environment configurations
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = (os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b")
GROQ_RPM = int((os.getenv("GROQ_RPM") or "30"))

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "gemini-2.0-flash-lite")
GEMINI_PAID_TERMS_CONFIRMED = (os.getenv("GEMINI_PAID_TERMS_CONFIRMED") or "false").lower() in ("true", "1", "yes")
GEMINI_RPM = int((os.getenv("GEMINI_RPM") or "15"))

LLM_PROVIDER_CHAIN = (os.getenv("LLM_PROVIDER_CHAIN") or "groq,gemini,rules").split(",")

# Process-lifetime disabled providers (e.g. 401/403 invalid credentials)
_disabled_providers: Dict[str, str] = {}


class LLMResult(BaseModel):
    """Normalized response from LLM client abstraction."""
    data: Any
    provider: str
    model: str
    degraded: bool = False
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    prompt_version: str = "v1"


# ── Circuit Breaker & Rate Limiter in Redis ────────────────────────────────────

def is_circuit_open(r, provider: str) -> bool:
    """Check if the circuit breaker is open for a provider."""
    if not r:
        return False
    try:
        state = r.get(f"breaker:{provider}:state")
        if state == "open":
            return True
        if state == "half_open":
            # In half-open state, allow a single probe
            probe_lock = r.set(f"breaker:{provider}:probe", "1", ex=10, nx=True)
            return not probe_lock
        return False
    except Exception:
        return False


def record_circuit_success(r, provider: str):
    """Record a successful call to close the circuit breaker."""
    if not r:
        return
    try:
        r.delete(f"breaker:{provider}:state", f"breaker:{provider}:failures", f"breaker:{provider}:probe")
    except Exception:
        pass


def record_circuit_failure(r, provider: str):
    """Record a provider failure; open breaker if >= 5 failures in 60s."""
    if not r:
        return
    try:
        key = f"breaker:{provider}:failures"
        fails = r.incr(key)
        if fails == 1:
            r.expire(key, 60)
        if fails >= 5:
            r.set(f"breaker:{provider}:state", "open", ex=120)
            logger.warning(f"Circuit breaker OPEN for provider '{provider}' (120s)")
    except Exception:
        pass


def check_provider_rate_budget(r, provider: str, rpm: int) -> bool:
    """Token bucket check for provider calls (atomic in Redis)."""
    if not r or rpm <= 0:
        return True
    try:
        today = time.strftime("%Y-%m-%d")
        daily_calls_key = f"llm:daily:{provider}:{today}:calls"
        r.incr(daily_calls_key)
        r.expire(daily_calls_key, 86400 * 3)

        key = f"rl:llm:{provider}"
        curr = r.incr(key)
        if curr == 1:
            r.expire(key, 60)
        return curr <= rpm
    except Exception:
        return True


# ── Usage Logger ─────────────────────────────────────────────────────────────

def log_llm_usage(
    org_id: Optional[str],
    user_id: Optional[str],
    request_id: Optional[str],
    task: str,
    provider: str,
    model: str,
    prompt_version: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
    outcome: str,
    error_code: Optional[str] = None,
    degraded: bool = False,
):
    """
    Log token usage and operational metrics to Postgres llm_usage table.
    STRICT SECURITY REQUIREMENT: Never stores prompt, completion, or message text.
    """
    if not org_id:
        return
    try:
        db_conn = get_db_connection()
        try:
            cur = db_conn.cursor()
            cur.execute("""
                INSERT INTO llm_usage (
                    organization_id, user_id, request_id, task,
                    provider, model, prompt_version,
                    prompt_tokens, completion_tokens, latency_ms,
                    outcome, error_code, degraded, created_at
                ) VALUES (
                    %s, %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s,
                    %s, %s, %s, now()
                )
            """, (
                org_id, user_id, request_id, task,
                provider, model, prompt_version,
                prompt_tokens, completion_tokens, latency_ms,
                outcome, error_code, degraded
            ))
            if hasattr(db_conn, "commit"):
                db_conn.commit()
        finally:
            db_conn.close()
    except Exception as e:
        logger.error(f"Failed to log LLM usage: {e}")


# ── Provider Implementations ──────────────────────────────────────────────────

class BaseProvider:
    name: str = "base"
    model: str = "base-model"

    def is_enabled(self) -> bool:
        return True

    async def complete_json(
        self,
        task: str,
        system_prompt: str,
        user_prompt: str,
        schema: Type[BaseModel],
        timeout: float = 30.0,
    ) -> Tuple[Optional[Dict[str, Any]], int, int, Optional[str]]:
        """Returns: (parsed_json, prompt_tokens, completion_tokens, error_code)"""
        raise NotImplementedError


class GroqProvider(BaseProvider):
    name = "groq"
    model = GROQ_MODEL

    def is_enabled(self) -> bool:
        api_key = os.getenv("GROQ_API_KEY", "")
        return bool(api_key and api_key != "your_api_key_here")

    async def complete_json(
        self,
        task: str,
        system_prompt: str,
        user_prompt: str,
        schema: Type[BaseModel],
        timeout: float = 30.0,
    ) -> Tuple[Optional[Dict[str, Any]], int, int, Optional[str]]:
        api_key = os.getenv("GROQ_API_KEY", "")
        if not api_key or api_key == "your_api_key_here":
            return None, 0, 0, "MISSING_KEY"

        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }
        sys_content = system_prompt
        if "json" not in sys_content.lower() and "json" not in user_prompt.lower():
            sys_content = f"{sys_content}\n\nRespond ONLY with a valid JSON object."
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": sys_content},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.0,
            "response_format": {"type": "json_object"}
        }

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=3.0)) as client:
                resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code == 429:
                    return None, 0, 0, "RATE_LIMITED"
                if resp.status_code in (401, 403):
                    return None, 0, 0, "AUTH_FAILURE"
                if resp.status_code >= 500:
                    return None, 0, 0, "PLATFORM_5XX"
                if resp.status_code != 200:
                    return None, 0, 0, f"HTTP_{resp.status_code}"

                data = resp.json()
                usage = data.get("usage", {})
                p_tok = usage.get("prompt_tokens", len(user_prompt) // 4)
                c_tok = usage.get("completion_tokens", 0)
                content = data["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                return parsed, p_tok, c_tok, None

        except httpx.TimeoutException:
            return None, 0, 0, "TIMEOUT"
        except json.JSONDecodeError:
            return None, 0, 0, "INVALID_JSON"
        except Exception as e:
            return None, 0, 0, f"ERROR_{type(e).__name__}"


class GeminiProvider(BaseProvider):
    name = "gemini"
    model = GEMINI_MODEL

    def is_enabled(self) -> bool:
        key = GEMINI_API_KEY or os.getenv("GEMINI_API_KEY", "")
        return bool(GEMINI_PAID_TERMS_CONFIRMED and key and key != "your_api_key_here")

    async def complete_json(
        self,
        task: str,
        system_prompt: str,
        user_prompt: str,
        schema: Type[BaseModel],
        timeout: float = 30.0,
    ) -> Tuple[Optional[Dict[str, Any]], int, int, Optional[str]]:
        # Enforce Gemini Content Gate (§6.2)
        if not GEMINI_PAID_TERMS_CONFIRMED:
            logger.info("GeminiProvider disabled: GEMINI_PAID_TERMS_CONFIRMED is false.")
            return None, 0, 0, "PAID_TERMS_NOT_CONFIRMED"

        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            return None, 0, 0, "MISSING_KEY"

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        payload = {
            "contents": [
                {"role": "user", "parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}
            ],
            "generationConfig": {
                "temperature": 0.0,
                "response_mime_type": "application/json"
            }
        }

        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=3.0)) as client:
                resp = await client.post(url, json=payload, headers=headers)
                if resp.status_code == 429:
                    return None, 0, 0, "RATE_LIMITED"
                if resp.status_code in (401, 403):
                    return None, 0, 0, "AUTH_FAILURE"
                if resp.status_code >= 500:
                    return None, 0, 0, "PLATFORM_5XX"
                if resp.status_code != 200:
                    return None, 0, 0, f"HTTP_{resp.status_code}"

                data = resp.json()
                usage = data.get("usageMetadata", {})
                p_tok = usage.get("promptTokenCount", len(user_prompt) // 4)
                c_tok = usage.get("candidatesTokenCount", 0)

                candidates = data.get("candidates", [])
                if not candidates or "content" not in candidates[0]:
                    return None, 0, 0, "SAFETY_BLOCKED"

                text = candidates[0]["content"]["parts"][0]["text"]
                parsed = json.loads(text)
                return parsed, p_tok, c_tok, None

        except httpx.TimeoutException:
            return None, 0, 0, "TIMEOUT"
        except json.JSONDecodeError:
            return None, 0, 0, "INVALID_JSON"
        except Exception as e:
            return None, 0, 0, f"ERROR_{type(e).__name__}"


class RuleBasedProvider(BaseProvider):
    name = "rules"
    model = "deterministic-heuristics"

    async def complete_json(
        self,
        task: str,
        system_prompt: str,
        user_prompt: str,
        schema: Type[BaseModel],
        timeout: float = 1.0,
    ) -> Tuple[Optional[Dict[str, Any]], int, int, Optional[str]]:
        """
        In-process rule-based fallback. Always succeeds, always marked degraded=True.
        """
        lower = user_prompt.lower()
        if task == "classify":
            # Check promotional / marketing / newsletter signals BEFORE urgent keywords
            # so fake-urgency marketing ("URGENT: 50% off alert") is never flagged Urgent_Fire.
            promo_signals = [
                "unsubscribe", "% off", "discount", "flash sale", "limited time",
                "coupon", "promo code", "special offer", "exclusive deal",
                "buy now", "shop now", "marketing@", "newsletter@", "offers@",
                "demo", "pricing", "webinar", "black friday", "cyber monday"
            ]
            if any(w in lower for w in promo_signals):
                category = "Cold_Outreach"
                urgency = 10
            elif any(w in lower for w in ["outage", "down", "emergency", "incident", "critical", "urgent", "broken", "p0", "sev1", "breach", "blocker", "ci gate", "pipeline failed", "build failed", "hotfix", "escalation", "constraint violation", "leakage"]):
                category = "Urgent_Fire"
                urgency = 85
            elif "subject: fyi:" in lower or any(w in lower for w in ["newsletter", "weekly digest", "monthly digest", "view in browser"]):
                category = "FYI_Read"
                urgency = 15
            elif any(w in lower for w in ["feedback needed", "pull request", "pr #", "investigate", "review", "todo", "action", "task", "approve"]):
                category = "Action_Required"
                urgency = 55
            elif any(w in lower for w in ["meeting", "calendar", "reschedule", "availability", "zoom", "google meet", "slot"]):
                category = "Scheduling"
                urgency = 50
            else:
                category = "FYI_Read"
                urgency = 15

            return {
                "category": category,
                "urgency_score": urgency,
                "short_summary": "Classified by rule-based heuristic fallback."
            }, len(user_prompt) // 4, 20, None

        elif task == "plan":
            return {
                "action": "archive_or_notify",
                "status": "pending",
                "suggested_draft": "",
                "intelligence_reasoning": "Rule-based fallback: automated actions disabled during degraded mode."
            }, len(user_prompt) // 4, 30, None

        return {}, 0, 0, "UNSUPPORTED_TASK"


# ── Central LLM Client ────────────────────────────────────────────────────────

class LLMClient:
    """Unified client orchestrating provider fallback, rate limits, and repair."""

    def __init__(self):
        self.providers: Dict[str, BaseProvider] = {
            "groq": GroqProvider(),
            "gemini": GeminiProvider(),
            "rules": RuleBasedProvider(),
        }

    async def complete_json(
        self,
        *,
        task: str,
        system: str,
        user: str,
        schema: Type[BaseModel],
        org_id: Optional[str] = None,
        user_id: Optional[str] = None,
        request_id: Optional[str] = None,
        prompt_version: str = "v1",
    ) -> LLMResult:
        """Execute JSON completion with automatic fallback chain and validation."""
        req_id = request_id or str(uuid.uuid4())
        r = get_redis_client()

        # Step 1: Pre-process and minimize input text
        sanitized_user = redact_for_llm(user)

        # Step 2: Traverse provider chain
        chain = [p.strip().lower() for p in LLM_PROVIDER_CHAIN if p.strip().lower() in self.providers]
        if "rules" not in chain:
            chain.append("rules")

        for provider_name in chain:
            provider = self.providers[provider_name]

            # 2a. Check if disabled for process lifetime
            if provider_name in _disabled_providers:
                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, 0, 0, 0, "skipped", _disabled_providers[provider_name]
                )
                continue

            # 2b. Gemini Paid Terms Gate
            if provider_name == "gemini" and not GEMINI_PAID_TERMS_CONFIRMED:
                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, 0, 0, 0, "skipped", "PAID_TERMS_NOT_CONFIRMED"
                )
                continue

            # 2c. Circuit Breaker Check
            if is_circuit_open(r, provider_name):
                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, 0, 0, 0, "skipped", "BREAKER_OPEN"
                )
                continue

            # 2d. Token Bucket Rate Check
            rpm = GROQ_RPM if provider_name == "groq" else (GEMINI_RPM if provider_name == "gemini" else 1000)
            if not check_provider_rate_budget(r, provider_name, rpm):
                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, 0, 0, 0, "skipped", "RATE_LIMITED"
                )
                continue

            # 2e. Execute Provider Call (with up to 1 retry on 5xx/timeout)
            start_t = time.time()
            data, p_tok, c_tok, err = await provider.complete_json(task, system, sanitized_user, schema)
            
            # Retry once on 5xx or timeout
            if err in ("TIMEOUT", "PLATFORM_5XX"):
                time.sleep(random.uniform(0.3, 0.6))
                data, p_tok, c_tok, err = await provider.complete_json(task, system, sanitized_user, schema)

            latency = int((time.time() - start_t) * 1000)

            if err:
                record_circuit_failure(r, provider_name)
                if err == "AUTH_FAILURE":
                    _disabled_providers[provider_name] = "AUTH_FAILURE"

                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, p_tok, c_tok, latency, "error", err
                )
                continue

            # 2f. Schema Validation & 1 Repair Attempt
            try:
                validated = schema.model_validate(data)
                record_circuit_success(r, provider_name)
                is_degraded = bool(provider_name == "rules")

                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, p_tok, c_tok, latency, "ok", degraded=is_degraded
                )

                return LLMResult(
                    data=validated,
                    provider=provider_name,
                    model=provider.model,
                    degraded=is_degraded,
                    prompt_tokens=p_tok,
                    completion_tokens=c_tok,
                    latency_ms=latency,
                    prompt_version=prompt_version
                )

            except ValidationError as val_err:
                logger.warning(f"Schema validation error on {provider_name}: {val_err}. Attempting 1 repair.")
                repair_prompt = (
                    f"{sanitized_user}\n\n"
                    f"Previous JSON output failed schema validation: {str(val_err)[:200]}.\n"
                    f"Fix the JSON structure strictly conforming to the requested schema."
                )
                repair_start = time.time()
                data_rep, p_tok_rep, c_tok_rep, err_rep = await provider.complete_json(task, system, repair_prompt, schema)
                repair_latency = latency + int((time.time() - repair_start) * 1000)

                if not err_rep and data_rep:
                    try:
                        validated = schema.model_validate(data_rep)
                        record_circuit_success(r, provider_name)
                        log_llm_usage(
                            org_id, user_id, req_id, task, provider_name, provider.model,
                            prompt_version, p_tok + p_tok_rep, c_tok + c_tok_rep, repair_latency, "ok"
                        )
                        return LLMResult(
                            data=validated,
                            provider=provider_name,
                            model=provider.model,
                            degraded=False,
                            prompt_tokens=p_tok + p_tok_rep,
                            completion_tokens=c_tok + c_tok_rep,
                            latency_ms=repair_latency,
                            prompt_version=prompt_version
                        )
                    except ValidationError:
                        pass

                record_circuit_failure(r, provider_name)
                log_llm_usage(
                    org_id, user_id, req_id, task, provider_name, provider.model,
                    prompt_version, p_tok, c_tok, repair_latency, "error", "SCHEMA_VALIDATION_FAILED"
                )
                continue

        # Step 3: Ultimate Fallback to RuleBasedProvider
        rules = self.providers["rules"]
        fallback_start = time.time()
        fb_data, _, _, _ = await rules.complete_json(task, system, sanitized_user, schema)
        validated = schema.model_validate(fb_data)
        fb_latency = int((time.time() - fallback_start) * 1000)

        log_llm_usage(
            org_id, user_id, req_id, task, "rules", rules.model,
            prompt_version, len(sanitized_user) // 4, 20, fb_latency, "fallback",
            error_code="ALL_PROVIDERS_FAILED", degraded=True
        )

        return LLMResult(
            data=validated,
            provider="rules",
            model=rules.model,
            degraded=True,
            prompt_tokens=len(sanitized_user) // 4,
            completion_tokens=20,
            latency_ms=fb_latency,
            prompt_version=prompt_version
        )


# Global singleton instance
llm_client = LLMClient()
