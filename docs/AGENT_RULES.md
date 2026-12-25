# MAILEO — STANDING RULES FOR THE CODING AGENT
Put this file's contents in your tool's persistent rules or instructions location (whatever it reads at the start of every session), and keep a copy in the repository as `docs/AGENT_RULES.md`.

These rules exist because earlier passes started specs that were not requested, reported "Verified" without running anything, and replaced real services with fakes. They apply to every task.

---

## 1. Scope control
1. Do only what the operator's **current message** explicitly asks. Never start another spec, phase, or feature on your own, even if the spec file is in the repository and even if you believe it is next.
2. If a task seems to require something outside the request, **stop and ask**.
3. Never remove, replace, or retire a component (a service, a workflow, a provider, a table) unless the operator explicitly approved that specific removal.

## 2. Gates and decisions
1. At every **STOP** marker in a spec, stop and wait. Do not continue past a STOP on your own and do not treat silence as approval.
2. These are **operator-only decisions**; propose options with evidence, never decide: Slack context mode, which embedder, keep or remove n8n, server size and region, the domain, how to read a platform's terms, notification levels/ladders/caps/channels, anything about legal or compliance.
3. Record a decision only when the operator wrote it, quoting their words and date, in the relevant document.
4. If a prerequisite gate in a spec is not met (for example a required sign-off), stop and say so.

## 3. Honest reporting
1. Begin every report with a section **"Never run"**: everything that was not executed for real, and why.
2. Use exactly these statuses: **Verified**, **Implemented but unverified**, **Not implemented**, **Blocked on operator**, **Deviation**.
3. **Verified** requires pasted output from a real run (commands and results, queries and results, transcripts, `docker ps`, `docker stats`). File references and test names are pointers, not evidence.
4. A test that used a fake, mock, or in-memory stand-in proves only that the code works against the stand-in. Label it *Implemented but unverified* for the real service.
5. **"Deviations: none" is allowed only after a diff** against the spec section. List every real deviation with the reason.
6. Do not invent numbers (memory sizes, timings, savings, coverage). Measure them, or write "estimate" and say how it was estimated.
7. Do not describe the product as compliant with any named standard, anywhere (code, docs, UI, reports).
8. Keep `docs/verification/STATUS.md` current: one table with each spec, its status in the five-way vocabulary, the open STOPs, and the pending operator tasks. Update it at the end of every task.

## 4. Real services
1. No fake or in-memory replacement for Redis, Postgres, the queue, or a provider in application code (development, staging, or production paths). Fakes are allowed **only** inside test fixtures and must be switched on explicitly for tests.
2. If a real service is unavailable (for example Docker is not running), say so and **stop that step**. Do not substitute another path silently.
3. Development, tests, CI and production use the **same** Postgres major version and image (with pgvector).
4. Anything depending on Redis for safety (locks, OAuth state, idempotency, security rate limits) must **fail closed** when Redis is unreachable. Only caches may fail open.

## 5. Spec work
1. Do not use any "smallest change", "lazy", or similar mode for spec work. Implement every checklist item or mark it **Not implemented** with a reason.
2. Do not trim scope to make a report look complete.
3. Follow the repository's conventions; when the repository contradicts a spec assumption, stop and report.

## 6. Security and privacy (always)
1. Never log, print, commit, or return in an API response: tokens, secrets, keys, phone numbers, message or email content, prompts or completions.
2. Content lives only in Postgres, encrypted per the project's format; queue messages, task arguments and Redis hold identifiers only.
3. Every new table: `organization_id`, row-level security and a matrix entry, a registered deleter, and audit entries.
4. Every new route is registered in the route policy; every new webhook verifies a signature or secret.
5. Never ask for, store, or echo the operator's passwords, card details, or private keys.

## 7. Migrations and releases
1. Migrations are forward-only and backward-compatible with the previous release (add before you remove).
2. Test migrations from an empty database and from a copy of the existing one, on real Postgres.
3. Never run destructive commands against a shared or production system without explicit operator confirmation.

## 8. When something goes wrong
1. Report the failure plainly with the evidence. Do not hide it inside a summary and do not "fix" it by weakening a check or a test.
2. If a fix would change a decision (architecture, provider, scope), stop and ask.
