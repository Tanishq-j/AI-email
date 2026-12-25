# Production Go-Live Checklist (Spec 06 §13)

**Target Date:** 2026-11-21  
**Lead:** DevOps & System Administrator

---

## Phase 1: Pre-Launch Verification

- [ ] **Infrastructure Provisioned:**
  - [ ] GCP VM created with chosen tier (e2-micro or e2-small) and 2GB swap.
  - [ ] Static external IPv4 reserved and attached to VM.
  - [ ] UFW firewall enabled (ports 22, 80, 443 allowed only).
  - [ ] Deploy user `maileo` configured with restricted SSH keys.
- [ ] **DNS & Certificates:**
  - [ ] DNS `A` record for `api.yourdomain.com` points to static IP.
  - [ ] DNS `CNAME` for `app.yourdomain.com` points to Cloudflare Pages.
  - [ ] Caddy loads and obtains valid TLS certificate for `api.yourdomain.com`.
- [ ] **Security Boundaries:**
  - [ ] Port 6379 (Redis) is **NOT reachable from the public internet**; Neon Postgres uses TLS (`sslmode=require`).
  - [ ] Preflight check (`python deploy/scripts/preflight.py`) runs with zero errors.
  - [ ] Application role `maileo_app` has `NOSUPERUSER, NOBYPASSRLS`.
  - [ ] Append-only trigger active on `audit_log`.

---

## Phase 2: Launch Deployment

- [ ] **Backend Deployment:**
  - [ ] Docker Compose brought up via `./deploy/scripts/deploy.sh <TAG>`.
  - [ ] `/health` returns `200 OK` (healthy).
  - [ ] `/health/ready` returns `200 OK` (database, redis, and broker ready).
  - [ ] Smoke tests `./deploy/scripts/smoke.sh https://api.yourdomain.com` pass 100%.
- [ ] **Frontend Deployment:**
  - [ ] Cloudflare Pages build succeeds.
  - [ ] App loads over HTTPS at `https://app.yourdomain.com`.
  - [ ] CSP and security headers confirmed via browser developer tools.
- [ ] **Provider Configuration Updated:**
  - [ ] Google OAuth redirect URI matches `https://api.yourdomain.com/api/v1/auth/google/callback`.
  - [ ] Slack redirect URI and event webhook URL match production hostname.
  - [ ] Atlassian redirect URI matches production hostname.

---

## Phase 3: Post-Launch & Smoke Flows

- [ ] **End-to-End Functional Test:**
  - [ ] Admin logs in via Google OAuth.
  - [ ] Connects Gmail account and sync cursor initializes.
  - [ ] Process one live inbound test email through ingestion -> RAG retrieval -> draft generation.
  - [ ] Draft approved and dispatched.
- [ ] **Operational Health:**
  - [ ] Superadmin navigates to Admin Console -> **System** tab.
  - [ ] Memory, CPU, Swap, Disk, and Container gauges report real metrics.
  - [ ] Google 100-user ledger displays accurate count.
  - [ ] Nightly backup job runs via `backup.sh` and produces `last_backup.json`.
- [ ] **48-Hour Review:**
  - [ ] GCP Billing Console checked for unexpected egress or resource charges.
  - [ ] System tab reports 0 OOM events or unexpected container restarts.
