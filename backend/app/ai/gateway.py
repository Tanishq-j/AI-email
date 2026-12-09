"""Multi-provider LLM gateway with Redis quota tracking, sticky sessions, and 429 cooldown."""
import logging
import os
import time
import httpx
from dataclasses import dataclass
from typing import Optional, Dict, Any, List

logger = logging.getLogger(__name__)


class RateLimitedError(Exception):
    def __init__(self, message: str, retry_after: int = 60):
        super().__init__(message)
        self.retry_after = retry_after


class ProviderError(Exception):
    pass


class LLMAllProvidersExhaustedError(RuntimeError):
    pass


@dataclass
class LLMResult:
    provider: str
    model: str
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0


PROVIDER_CONFIGS: List[Dict[str, Any]] = [
    {
        "provider": "groq",
        "model": (os.getenv("GROQ_MODEL") or "qwen/qwen3.8-27b"),
        "api_key_env": "GROQ_API_KEY",
        "rpm": int((os.getenv("GROQ_RPM") or "30")),
        "rpd": int((os.getenv("GROQ_RPD") or "14400")),
        "tpd": int((os.getenv("GROQ_TPD") or "500000")),
        "max_context_tokens": int((os.getenv("GROQ_MAX_CTX") or "8192")),
    },
    {
        "provider": "gemini",
        "model": (os.getenv("GEMINI_MODEL") or "gemini-flash-latest"),
        "api_key_env": "GEMINI_API_KEY",
        "rpm": int((os.getenv("GEMINI_RPM") or "15")),
        "rpd": int((os.getenv("GEMINI_RPD") or "1500")),
        "tpd": int((os.getenv("GEMINI_TPD") or "1000000")),
        "max_context_tokens": int((os.getenv("GEMINI_MAX_CTX") or "32768")),
    },
    {
        "provider": "openrouter",
        "model": (os.getenv("OPENROUTER_MODEL") or "openrouter/free"),
        "api_key_env": "OPENROUTER_API_KEY",
        "rpm": int((os.getenv("OPENROUTER_RPM") or "20")),
        "rpd": int((os.getenv("OPENROUTER_RPD") or "200")),
        "tpd": int((os.getenv("OPENROUTER_TPD") or "500000")),
        "max_context_tokens": int((os.getenv("OPENROUTER_MAX_CTX") or "8192")),
    },
]


class LLMGateway:
    def __init__(self, redis_client=None, db_conn=None):
        self.redis = redis_client
        self.db_conn = db_conn

    def _priority_order(self, session_id: Optional[str]) -> List[Dict[str, Any]]:
        ordered = list(PROVIDER_CONFIGS)
        sticky = self.redis.get(f"demo_session:{session_id}:last_provider") if (self.redis and session_id) else None
        if sticky:
            ordered.sort(key=lambda c: 0 if c["provider"] == sticky else 1)
        return ordered

    def _in_cooldown(self, provider: str, model: str) -> bool:
        if not self.redis:
            return False
        until = self.redis.get(f"llm_quota:{provider}:{model}:cooldown_until")
        return bool(until and float(until) > time.time())

    def _has_quota(self, cfg: Dict[str, Any], estimated_tokens: int) -> bool:
        if not self.redis:
            return True
        p, m = cfg["provider"], cfg["model"]
        rpm = int(self.redis.get(f"llm_quota:{p}:{m}:rpm") or 0)
        rpd = int(self.redis.get(f"llm_quota:{p}:{m}:rpd") or 0)
        tpd = int(self.redis.get(f"llm_quota:{p}:{m}:tpd") or 0)
        return rpm < cfg["rpm"] and rpd < cfg["rpd"] and (tpd + estimated_tokens) <= cfg["tpd"]

    def _record_usage(self, cfg: Dict[str, Any], tokens: int) -> None:
        if not self.redis:
            return
        p, m = cfg["provider"], cfg["model"]
        pipe = self.redis.pipeline()
        for suffix, ttl, amt in (("rpm", 60, 1), ("rpd", 86400, 1), ("tpd", 86400, max(tokens, 1))):
            k = f"llm_quota:{p}:{m}:{suffix}"
            pipe.incrby(k, amt)
            pipe.expire(k, ttl)
        pipe.execute()

    def _set_cooldown(self, provider: str, model: str, retry_after: int = 60) -> None:
        if self.redis:
            self.redis.setex(f"llm_quota:{provider}:{model}:cooldown_until", retry_after, str(time.time() + retry_after))

    def _set_sticky(self, session_id: Optional[str], provider: str) -> None:
        if self.redis and session_id:
            ttl = int((os.getenv("DEMO_SESSION_TTL_MINUTES") or "120")) * 60
            self.redis.setex(f"demo_session:{session_id}:last_provider", ttl, provider)

    def _log_call(self, session_id: Optional[str], provider: str, model: str, outcome: str, latency_ms: int, pt: int = 0, ct: int = 0) -> None:
        if not self.db_conn:
            return
        try:
            with self.db_conn.cursor() as cur:
                cur.execute("SELECT organization_id FROM demo_sessions WHERE id = %s", (session_id,)) if session_id else None
                row = cur.fetchone() if session_id else None
                org_id = row[0] if (row and row[0]) else None
                if not org_id:
                    cur.execute("SELECT id FROM organizations LIMIT 1")
                    org_row = cur.fetchone()
                    org_id = org_row[0] if org_row else None
                if not org_id:
                    return
                cur.execute(
                    """
                    INSERT INTO llm_usage (organization_id, task, provider, model, demo_session_id, outcome, latency_ms, prompt_tokens, completion_tokens, degraded)
                    VALUES (%s, 'demo_gateway', %s, %s, %s, %s, %s, %s, %s, false)
                    """,
                    (org_id, provider, model, session_id, outcome, latency_ms, pt, ct),
                )
            self.db_conn.commit()
        except Exception as e:
            logger.warning("LLMGateway._log_call DB write failed: %s", e)
            self.db_conn.rollback()

    def _call(self, cfg: Dict[str, Any], api_key: str, messages: list, system_prompt: str) -> LLMResult:
        p, m = cfg["provider"], cfg["model"]
        max_chars = cfg["max_context_tokens"] * 3
        prompt_text = (f"{system_prompt}\n\n" if system_prompt else "") + "\n".join(str(msg.get("content", "")) for msg in messages)
        prompt_text = prompt_text[:max_chars]

        timeout = 8.0 if p == "gemini" else 20.0
        with httpx.Client(timeout=timeout) as client:
            if p == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={api_key}"
                resp = client.post(url, json={"contents": [{"parts": [{"text": prompt_text}]}]})
                if resp.status_code == 429:
                    raise RateLimitedError("Gemini 429")
                if resp.status_code >= 400:
                    raise ProviderError(f"HTTP {resp.status_code}")
                data = resp.json()
                usage = data.get("usageMetadata", {})
                return LLMResult(
                    provider=p, model=m,
                    text=data["candidates"][0]["content"]["parts"][0]["text"],
                    prompt_tokens=usage.get("promptTokenCount", 0),
                    completion_tokens=usage.get("candidatesTokenCount", 0),
                )

            urls = {
                "groq": "https://api.groq.com/openai/v1/chat/completions",
                "mistral": "https://api.mistral.ai/v1/chat/completions",
                "openrouter": "https://openrouter.ai/api/v1/chat/completions",
            }
            msgs = ([{"role": "system", "content": system_prompt}] if system_prompt else []) + messages
            resp = client.post(
                urls[p],
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": m, "messages": msgs, "max_tokens": 256},
            )
            if resp.status_code == 429:
                raise RateLimitedError(f"{p} 429", int(resp.headers.get("retry-after", "60")))
            if resp.status_code >= 400:
                raise ProviderError(f"HTTP {resp.status_code}")
            data = resp.json()
            usage = data.get("usage", {})
            return LLMResult(
                provider=p, model=m,
                text=data["choices"][0]["message"]["content"],
                prompt_tokens=usage.get("prompt_tokens", 0),
                completion_tokens=usage.get("completion_tokens", 0),
            )

    def complete(
        self,
        session_id: Optional[str],
        messages: list,
        system_prompt: str = "",
        tools: Optional[list] = None,
        response_schema: Optional[dict] = None,
    ) -> LLMResult:
        estimated_tokens = max(1, (len(system_prompt) + sum(len(str(m.get("content", ""))) for m in messages)) // 4)
        last_error: Optional[Exception] = None

        for cfg in self._priority_order(session_id):
            if not cfg.get("enabled", True):
                continue
            p, m = cfg["provider"], cfg["model"]
            api_key = os.getenv(cfg["api_key_env"], "").strip()
            if not api_key or api_key.startswith("<paste-"):
                continue
            if self._in_cooldown(p, m) or not self._has_quota(cfg, estimated_tokens):
                continue

            t0 = time.monotonic()
            try:
                res = self._call(cfg, api_key, messages, system_prompt)
                res.latency_ms = int((time.monotonic() - t0) * 1000)
                self._record_usage(cfg, res.prompt_tokens + res.completion_tokens or estimated_tokens)
                self._log_call(session_id, p, m, "ok", res.latency_ms, res.prompt_tokens, res.completion_tokens)
                self._set_sticky(session_id, p)
                return res
            except RateLimitedError as e:
                latency_ms = int((time.monotonic() - t0) * 1000)
                self._set_cooldown(p, m, e.retry_after)
                self._log_call(session_id, p, m, "fallback", latency_ms)
                last_error = e
            except Exception as e:
                latency_ms = int((time.monotonic() - t0) * 1000)
                self._log_call(session_id, p, m, "error", latency_ms)
                last_error = e

        raise LLMAllProvidersExhaustedError(str(last_error or "No provider available"))


def call_llm_gateway(
    prompt: str,
    *,
    db_conn=None,
    redis_client=None,
    demo_session_id: Optional[str] = None,
    sticky_provider: Optional[str] = None,
) -> Dict[str, Any]:
    """Compatibility wrapper for existing callers."""
    gw = LLMGateway(redis_client=redis_client, db_conn=db_conn)
    if sticky_provider and redis_client and demo_session_id:
        gw._set_sticky(demo_session_id, sticky_provider)
    res = gw.complete(demo_session_id, [{"role": "user", "content": prompt}])
    return {
        "provider": res.provider,
        "model": res.model,
        "text": res.text,
        "prompt_tokens": res.prompt_tokens,
        "completion_tokens": res.completion_tokens,
    }
