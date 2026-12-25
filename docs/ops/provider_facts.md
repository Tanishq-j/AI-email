# Provider Facts & Platform Policy Verifications (Spec 06 §0, §8)

**Verification Date:** 2026-11-21  
**Auditor:** Maileo DevOps Implementation

---

## 1. Google Cloud Platform (GCP) Compute Engine

- **Always Free e2-micro Availability:**
  - Includes 1 non-preemptible `e2-micro` VM instance per month in approved US regions (`us-central1`, `us-east1`, `us-west1`).
  - Includes 30 GB standard persistent disk per month.
  - In-use external IPv4 addresses are billed at ~$0.005/hr (~$3.65/mo) as of 2024.
- **Identity-Aware Proxy (IAP) SSH Tunneling:**
  - IAP TCP forwarding allows secure SSH access to VMs without exposing port 22 to the public internet. Free of charge within standard network limits.
- **Google Cloud Storage (GCS) Always Free:**
  - 5 GB-months of Regional Storage in US regions.
  - 5,000 Class A (write/list) operations, 50,000 Class B (read) operations per month.

---

## 2. Cloudflare Pages & DNS

- **Pages Hosting Free Tier:**
  - Unlimited sites, unlimited bandwidth, 500 builds per month, custom domains with automatic SSL/TLS certificates.
  - Free global CDN and DDoS mitigation.
- **Custom Domains with External DNS:**
  - Cloudflare Pages supports custom domains even if the root zone's nameservers are not hosted on Cloudflare (using CNAME verification).

---

## 3. Domain Registration Routes

- **GitHub Student Developer Pack:**
  - Namecheap offers 1 free `.me` domain registration for 1 year with free WhoisGuard privacy protection.
  - Name.com offers 1 free domain registration for eligible TLDs (`.live`, `.tech`, etc.).
  - Renewals revert to standard pricing after 12 months; credit card or verified student status required at checkout.
- **Fallback: `is-a.dev` Subdomain Service:**
  - Free subdomain registration (`<name>.is-a.dev`) maintained by open-source community via GitHub pull requests.
  - Supports `A`, `CNAME`, `TXT`, and `MX` records.
  - Does NOT support custom nameserver delegation; Cloudflare proxy cannot sit in front, but Cloudflare Pages CNAME and direct VM A records work reliably.

---

## 4. Google OAuth 100-User Ledger Limit

- When an OAuth client is in **Testing** publishing mode, only accounts added to the Google Cloud Console "Test Users" allowlist can authorize the application (up to 100 test users max).
- When flipped to **Production (Unverified)**:
  - Any external Google user can authorize the app, but Google displays the "Google hasn't verified this app" consent warning screen.
  - A strict platform limit of **100 total distinct user authorizations** applies until the app undergoes formal Google verification.
  - The System Tab maintains an automated ledger of distinct Google authorizations to trigger warnings at 80 users.
