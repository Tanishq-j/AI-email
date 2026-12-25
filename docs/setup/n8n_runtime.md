# n8n Runtime Configuration (Spec 02 §10.5)

To operate n8n securely as a low-overhead, internal-only thin proxy executor without retaining sensitive user payload or execution history, set the following environment variables on the n8n container / process:

---

## 1. Execution Data Retention & Security

```bash
# Disable storage of successful executions (zero memory leak, zero privacy exposure)
EXECUTIONS_DATA_SAVE_ON_SUCCESS=none

# Retain error executions briefly for troubleshooting (pruned automatically)
EXECUTIONS_DATA_SAVE_ON_ERROR=all
EXECUTIONS_DATA_MAX_AGE=24 # hours
EXECUTIONS_DATA_PRUNE=true

# Explicit persistent encryption key (BACK THIS UP!)
N8N_ENCRYPTION_KEY=your_generated_64char_hex_encryption_key

# Disable public usage metrics & diagnostics
N8N_DIAGNOSTICS_ENABLED=false
N8N_VERSION_NOTIFICATIONS_ENABLED=false
N8N_PERSONALIZATION_ENABLED=false

# Restrict execution mode
N8N_DISABLE_PRODUCTION_MAIN_PROCESS=false
```

---

## 2. Resource Constraints & Networking

```bash
# Constrain Node.js heap for small VM footprint (384MB - 512MB max)
NODE_OPTIONS=--max-old-space-size=384

# Webhook internal endpoint
N8N_WEBHOOK_SECRET=your_random_internal_secret_key
WEBHOOK_URL=http://n8n:5678/
```

> [!IMPORTANT]
> n8n must NEVER be exposed publicly on the internet. It must only be reachable internally from the backend application container over the Docker internal bridge network.
