# DNS & Hostname Routing Plan (Spec 06 §8)

**Target Domain:** `yourdomain.com` (or `<name>.is-a.dev`)  
**Architecture:** Frontend on Cloudflare Pages; Backend API on GCP VM via Caddy

---

## 1. Hostname Topology

| Hostname | Purpose | Target / Destination | Record Type | Proxy Status |
| :--- | :--- | :--- | :---: | :---: |
| `app.yourdomain.com` | User-facing React SPA | `<project-name>.pages.dev` | `CNAME` | Proxied by Cloudflare |
| `api.yourdomain.com` | FastAPI API & Webhooks | Static External IPv4 of GCP VM (`34.x.x.x`) | `A` | DNS-Only (Direct to Caddy) |

---

## 2. DNS Records Table

| Name | Type | Value | TTL | Note |
| :--- | :---: | :--- | :---: | :--- |
| `app` | `CNAME` | `maileo-app.pages.dev` | Auto | Added via Cloudflare Pages custom domain setup |
| `api` | `A` | `34.xxx.xxx.xxx` (Static VM IP) | 300s | Points directly to Caddy on VM |
| `_acme-challenge.api` | `TXT` | ACME validation (handled by Caddy) | Auto | Managed automatically via HTTP-01 or DNS-01 |

---

## 3. SSL/TLS Certificate Provisioning

- **Frontend (`app.yourdomain.com`)**: Handled transparently by Cloudflare with Universal SSL (Edge certificate).
- **Backend (`api.yourdomain.com`)**: Handled automatically by Caddy via Let's Encrypt / ZeroSSL with HTTP-01 challenge over port 80.
- **Port Requirements:** Ports 80 and 443 must be reachable on the GCP firewall for ACME validation and HTTPS traffic.

---

## 4. Provider Console Updates Upon DNS Go-Live

Once DNS resolves to the production static IP:
1. **Google Cloud Console (OAuth 2.0 Credentials)**:
   - Authorized JavaScript origins: `https://app.yourdomain.com`
   - Authorized redirect URIs: `https://api.yourdomain.com/api/v1/auth/google/callback`
2. **Slack API Developer Portal**:
   - Redirect URL: `https://api.yourdomain.com/api/v1/connections/slack/callback`
   - Event Subscriptions Request URL: `https://api.yourdomain.com/api/v1/webhooks/slack/events`
3. **Atlassian Developer Console**:
   - Authorization callback URL: `https://api.yourdomain.com/api/v1/connections/jira/callback`
4. **Environment Variables**:
   - `APP_BASE_URL=https://app.yourdomain.com`
   - `API_BASE_URL=https://api.yourdomain.com`
   - `CORS_ALLOWED_ORIGINS=https://app.yourdomain.com`
