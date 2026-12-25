# Maileo Production Operations Runbook (Spec 06 §14)

This runbook covers day-to-day operations, deployments, troubleshooting, security maintenance, and disaster recovery procedures for the Maileo single-VM production deployment.

---

## 1. Routine Container Operations

Connect to the server via SSH:
```bash
ssh maileo@<STATIC_VM_IP>
cd /opt/maileo
```

### View Status & Resource Consumption
```bash
docker compose -f docker-compose.prod.yml ps
docker stats --no-stream
```

### View Service Logs
```bash
# Backend logs
docker compose -f docker-compose.prod.yml logs -f --tail=100 backend

# Celery Worker logs
docker compose -f docker-compose.prod.yml logs -f --tail=100 worker

# Caddy access logs
docker compose -f docker-compose.prod.yml logs -f --tail=100 caddy
```

### Restart a Service
```bash
docker compose -f docker-compose.prod.yml restart backend
docker compose -f docker-compose.prod.yml restart worker
```

---

## 2. Deployments & Rollbacks

### Executing a Deployment
```bash
/opt/maileo/deploy/scripts/deploy.sh <COMMIT_SHA>
```
*The script automatically creates a pre-deploy database snapshot, validates configuration with `preflight.py`, applies database migrations, updates containers, tests `/health/ready`, and verifies smoke tests.*

### Rolling Back to Previous Version
If a problem is detected post-deployment:
```bash
/opt/maileo/deploy/scripts/rollback.sh <PREVIOUS_COMMIT_SHA>
```

---

## 3. Backups & Restore Drills

### Manual On-Demand Backup
```bash
/opt/maileo/deploy/scripts/backup.sh
```
*Outputs an encrypted archive to `/opt/maileo/backups/daily/` and updates `/var/lib/maileo/last_backup.json`.*

### Restoring into a Scratch Database (Verification Drill)
```bash
/opt/maileo/deploy/scripts/restore.sh /opt/maileo/backups/daily/maileo_backup_<TIMESTAMP>.dump.age email_intelligence_scratch
```

---

## 4. Security & Cryptographic Maintenance

### Rotating Content Encryption Keys
1. Generate a new 32-byte URL-safe base64 Fernet key:
   ```bash
   python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
2. Edit `/opt/maileo/.env.prod` and prepend the new key to `TOKEN_ENCRYPTION_KEYS`:
   ```bash
   TOKEN_ENCRYPTION_KEYS=<NEW_KEY>,<OLD_KEY>
   ```
3. Restart containers:
   ```bash
   docker compose -f docker-compose.prod.yml restart backend worker
   ```
4. Run re-encryption rotation CLI:
   ```bash
   docker exec -it maileo_backend python -m app.cli crypto rotate
   ```
5. Once all records report the new key ID, remove the old key from `TOKEN_ENCRYPTION_KEYS`.

---

## 5. Troubleshooting & Incident Management

### Scenario A: High Memory / OOM Protection
If the System tab reports RAM > 85%:
1. Check container memory usage: `docker stats --no-stream`.
2. Inspect Celery worker memory consumption. If worker has grown, trigger child recycle:
   ```bash
   docker compose -f docker-compose.prod.yml restart worker
   ```
3. If swap usage is increasing, verify disk space with `df -h`.

### Scenario B: Emergency Ingestion Pause
If downstream email APIs or LLM providers are failing:
1. Set `QUEUE_ENABLED=false` in `/opt/maileo/.env.prod`.
2. Reload backend and worker:
   ```bash
   docker compose -f docker-compose.prod.yml restart backend worker
   ```
3. Inbound emails will be queued safely in Redis without triggering downstream actions.

### Scenario C: Celery Queue Unsticking & Dead Letters
1. Check task failures in Admin Console Queue tab or via query:
   ```bash
   docker exec -it maileo_backend python -c "
   from app.database import get_system_connection
   conn = get_system_connection()
   cur = conn.cursor()
   cur.execute('SELECT task_name, count(*) FROM task_failures GROUP BY task_name;')
   print(cur.fetchall())
   "
   ```
2. Requeue or resolve failed tasks through the Admin Console.

### Scenario D: Google 100-User Ledger Approaching Limit
When the System tab warns that distinct Google accounts connected >= 80:
1. Check current ledger in Admin Console -> System tab.
2. Review pending signups and suspend unused test accounts.
3. Prepare application for formal Google App Verification review to lift the 100-user cap.
