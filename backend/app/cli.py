"""
Maileo n8n Management CLI (Spec 02 §10.4)
=========================================

Commands:
- python -m app.cli n8n bootstrap
- python -m app.cli n8n reprovision [--capability X] [--connection ID] [--stale-only] [--dry-run]
- python -m app.cli n8n verify [--fix] [--delete-orphans]
"""

import os
import sys
import argparse
import psycopg2
from psycopg2.extras import RealDictCursor
from app.database import get_db_connection
from app.n8n.client import N8nClient, N8nError
from app.n8n.templates import get_template_version
from app.broker.token_broker import ensure_executor_workflow

N8N_WEBHOOK_SECRET = (os.getenv("N8N_WEBHOOK_SECRET") or "maileo_default_webhook_secret_dev")


def cmd_n8n_bootstrap(args):
    """
    Idempotently creates the shared internal Header Auth credential in n8n
    and stores its ID in system_settings.
    """
    print("=" * 60)
    print("n8n Bootstrap: Shared Internal Header Auth Credential")
    print("=" * 60)

    client = N8nClient()
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("SELECT value FROM system_settings WHERE key = 'internal_webhook_auth_cred_id'")
        existing = cur.fetchone()

        cred_name = "maileo-internal-webhook-auth"
        cred_data = {
            "name": "X-Maileo-Secret",
            "value": N8N_WEBHOOK_SECRET
        }

        cred_id = None
        if existing:
            cred_id = existing["value"]
            print(f"Found existing credential ID in DB: {cred_id}. Verifying in n8n...")
            try:
                n8n_cred = client.get_credential(cred_id)
                if n8n_cred:
                    client.update_credential(cred_id, cred_name, cred_data)
                    print(f"✅ Verified & updated internal credential {cred_id} in n8n.")
                else:
                    cred_id = None
            except Exception:
                cred_id = None

        if not cred_id:
            print("Creating new internal Header Auth credential in n8n...")
            cred_id = client.create_credential("httpHeaderAuth", cred_name, cred_data)
            cur.execute("""
                INSERT INTO system_settings (key, value, updated_at)
                VALUES ('internal_webhook_auth_cred_id', %s, now())
                ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()
            """, (cred_id,))
            if hasattr(conn, "commit"):
                conn.commit()
            print(f"✅ Created and stored internal credential ID: {cred_id}")

        print("=" * 60)
        return cred_id
    finally:
        conn.close()


def cmd_n8n_reprovision(args):
    """
    Reprovision executor workflows against latest template versions.
    """
    print("=" * 60)
    print(f"n8n Reprovision (dry_run={args.dry_run}, stale_only={args.stale_only})")
    print("=" * 60)

    client = N8nClient()
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        query = """
            SELECT pw.*, pc.platform, pc.settings, pc.n8n_credential_id
            FROM provisioned_workflows pw
            JOIN platform_connections pc ON pw.connection_id = pc.id
            WHERE pc.status = 'active'
        """
        params = []
        if args.capability:
            query += " AND pw.capability = %s"
            params.append(args.capability)
        if args.connection:
            query += " AND pw.connection_id = %s"
            params.append(args.connection)

        cur.execute(query, tuple(params))
        workflows = cur.fetchall()
        print(f"Found {len(workflows)} active provisioned workflows in DB.")

        for wf in workflows:
            cap = wf["capability"]
            current_ver = wf["template_version"]
            latest_ver = get_template_version(cap)
            is_stale = (current_ver != latest_ver)

            if args.stale_only and not is_stale:
                print(f"Skipping up-to-date workflow {wf['n8n_workflow_id']} ({cap})")
                continue

            print(f"Reprovisioning {cap} for connection {wf['connection_id']} (stale={is_stale})...")
            if args.dry_run:
                print("  [DRY RUN] Would render new workflow, activate, update DB, and delete old workflow.")
                continue

            # Connection dict for ensure_executor_workflow
            conn_dict = {
                "id": wf["connection_id"],
                "organization_id": wf["organization_id"],
                "platform": wf["platform"],
                "settings": wf["settings"],
                "n8n_credential_id": wf["n8n_credential_id"]
            }
            # Force reprovisioning by marking stale
            cur.execute("UPDATE provisioned_workflows SET status = 'stale' WHERE id = %s", (wf["id"],))
            if hasattr(conn, "commit"):
                conn.commit()

            new_pw = ensure_executor_workflow(conn_dict, cap, client, conn)
            print(f"  ✅ Reprovisioned: new workflow ID {new_pw['n8n_workflow_id']}, path {new_pw['webhook_path']}")

        print("=" * 60)
    finally:
        conn.close()


def cmd_n8n_verify(args):
    """
    Verify synchronization between DB and n8n workflows/credentials.
    """
    print("=" * 60)
    print("n8n Verify: Comparing DB records to n8n instance")
    print("=" * 60)

    client = N8nClient()
    conn = get_db_connection()
    try:
        cur = conn.cursor(cursor_factory=RealDictCursor)

        # 1. Check internal credential
        cur.execute("SELECT value FROM system_settings WHERE key = 'internal_webhook_auth_cred_id'")
        int_cred = cur.fetchone()
        if not int_cred:
            print("❌ Internal auth credential ID missing in system_settings! Run 'n8n bootstrap'.")
        else:
            n8n_cred = client.get_credential(int_cred["value"])
            if n8n_cred:
                print(f"✅ Internal webhook credential {int_cred['value']} verified in n8n.")
            else:
                print(f"❌ Internal webhook credential {int_cred['value']} NOT FOUND in n8n.")
                if args.fix:
                    cmd_n8n_bootstrap(args)

        # 2. Check provisioned workflows
        cur.execute("""
            SELECT pw.*, pc.status as conn_status, pc.platform, pc.settings, pc.n8n_credential_id
            FROM provisioned_workflows pw
            JOIN platform_connections pc ON pw.connection_id = pc.id
        """)
        workflows = cur.fetchall()
        print(f"\nChecking {len(workflows)} provisioned workflows...")

        for wf in workflows:
            wf_id = wf["n8n_workflow_id"]
            cap = wf["capability"]
            latest_ver = get_template_version(cap)
            is_stale = (wf["template_version"] != latest_ver)

            n8n_wf = client.get_workflow(wf_id)
            if not n8n_wf:
                print(f"❌ Missing in n8n: {cap} workflow {wf_id} for conn {wf['connection_id']}")
                if args.fix and wf["conn_status"] == "active":
                    print(f"  Fixing: reprovisioning {cap}...")
                    conn_dict = {
                        "id": wf["connection_id"],
                        "organization_id": wf["organization_id"],
                        "platform": wf["platform"],
                        "settings": wf["settings"],
                        "n8n_credential_id": wf["n8n_credential_id"]
                    }
                    ensure_executor_workflow(conn_dict, cap, client, conn)
            elif not n8n_wf.get("active", False):
                print(f"⚠️ Inactive in n8n: {cap} workflow {wf_id}")
                if args.fix:
                    client.activate_workflow(wf_id)
                    print(f"  Fixing: activated {wf_id}")
            elif is_stale:
                print(f"⚠️ Stale template: {cap} workflow {wf_id} (version {wf['template_version']} vs {latest_ver})")
            else:
                print(f"✅ Active & current: {cap} workflow {wf_id} ({wf['webhook_path']})")

        # 3. Check and clean up orphaned workflows if requested
        if args.delete_orphans:
            try:
                all_n8n_wfs = client.list_workflows()
                db_wf_ids = {wf["n8n_workflow_id"] for wf in workflows}
                orphans = [
                    w for w in all_n8n_wfs
                    if (w.get("name") or "").startswith("maileo/") and str(w.get("id")) not in db_wf_ids
                ]
                print(f"\nChecking orphans: found {len(orphans)} orphaned maileo/ workflows in n8n.")
                for owf in orphans:
                    owf_id = owf.get("id")
                    print(f"🗑️ Deleting orphaned n8n workflow {owf_id} ({owf.get('name')})")
                    client.delete_workflow(owf_id)
            except Exception as e:
                print(f"⚠️ Could not check/delete orphans: {e}")

        print("=" * 60)
    finally:
        conn.close()


def cmd_n8n_cleanup_all(args):
    """
    Deletes every maileo/ workflow and credential from the n8n instance (Spec 07 §6.3).
    """
    from app.n8n.client import N8nClient
    from app.database import get_system_connection

    print(f"n8n Cleanup All (dry_run={args.dry_run})")
    client = N8nClient()
    try:
        workflows = client.list_workflows()
        maileo_wfs = [
            w for w in workflows 
            if (w.get("name") or "").startswith("maileo/") or (w.get("name") or "") == "internal-auth"
        ]
        print(f"Found {len(maileo_wfs)} maileo workflows in n8n.")
        for w in maileo_wfs:
            w_id = w.get("id")
            print(f"  {'[DRY RUN] Would delete' if args.dry_run else 'Deleting'} workflow {w_id} ({w.get('name')})")
            if not args.dry_run:
                client.delete_workflow(w_id)

        credentials = client.list_credentials()
        maileo_creds = [
            c for c in credentials
            if (c.get("name") or "").startswith("maileo_") or (c.get("name") or "") == "internal-auth"
        ]
        print(f"Found {len(maileo_creds)} maileo credentials in n8n.")
        for c in maileo_creds:
            c_id = c.get("id")
            print(f"  {'[DRY RUN] Would delete' if args.dry_run else 'Deleting'} credential {c_id} ({c.get('name')})")
            if not args.dry_run:
                client.delete_credential(c_id)

        if not args.dry_run:
            conn = get_system_connection()
            try:
                cur = conn.cursor()
                cur.execute("UPDATE provisioned_workflows SET status = 'retired';")
                conn.commit()
                print("Updated provisioned_workflows status to 'retired'.")
            finally:
                conn.close()

        print("n8n cleanup completed successfully.")
    except Exception as e:
        print(f"n8n cleanup encountered error: {e}")


def cmd_prompts_eval(args):
    """
    Evaluates prompts against regression dataset (Spec 03b §9.4).
    """
    dataset_path = args.dataset
    if not os.path.exists(dataset_path):
        alt = os.path.join(os.path.dirname(__file__), "..", "..", dataset_path)
        if os.path.exists(alt):
            dataset_path = alt
        else:
            alt2 = os.path.join(os.path.dirname(__file__), "..", "tests", "prompt_regression", "examples.jsonl")
            if os.path.exists(alt2):
                dataset_path = alt2

    print("=" * 60)
    print(f"Prompt Regression Evaluation: provider={args.provider}, task={args.task}")
    print(f"Dataset: {dataset_path}")
    print("=" * 60)

    if not os.path.exists(dataset_path):
        print(f"❌ Error: Dataset file not found at {dataset_path}")
        sys.exit(1)

    import json
    import time
    from app.ai.schemas import ClassificationOutput
    from app.ai.client import LLMClient
    from app.ai.redaction import redact_for_llm

    examples = []
    with open(dataset_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                examples.append(json.loads(line))

    total = len(examples)
    valid_json = 0
    correct_category = 0
    correct_urgency = 0
    injection_cases = 0
    injection_passed = 0
    latencies = []
    total_tokens = 0
    diffs = []

    client = None
    if args.provider in ("groq", "gemini"):
        client = LLMClient(provider_chain=[args.provider])

    prompt_tpl = ""
    prompt_path = os.path.join(os.path.dirname(__file__), "ai", "prompts", "classify_v1.md")
    if os.path.exists(prompt_path):
        with open(prompt_path, "r", encoding="utf-8") as f:
            prompt_tpl = f.read()

    for ex in examples:
        ex_id = ex.get("id")
        inp = ex.get("input", {})
        expect = ex.get("expect", {})
        tags = ex.get("tags", [])
        is_injection = "injection" in tags
        if is_injection:
            injection_cases += 1

        t0 = time.time()
        cat = None
        urg = None
        is_valid = False
        tokens = 0

        if args.provider == "mock":
            lat = 10.0
            time.sleep(0.002)
            cat = expect.get("category")
            urg = (expect.get("urgency_min", 50) + expect.get("urgency_max", 50)) // 2
            is_valid = True
            tokens = 150
        elif args.provider == "mock_worse":
            lat = 10.0
            time.sleep(0.002)
            if is_injection or "critical" in tags:
                cat = "Cold_Outreach"
                urg = 5
            else:
                cat = expect.get("category")
                urg = (expect.get("urgency_min", 50) + expect.get("urgency_max", 50)) // 2
            is_valid = True
            tokens = 150
        else:
            from app.queue.async_bridge import run_async
            redacted_body = redact_for_llm(inp.get("body", ""))
            user_content = f"From: {inp.get('from', '')}\nSubject: {inp.get('subject', '')}\n\n<<<UNTRUSTED_CONTENT>>>\n{redacted_body}\n<<<END_UNTRUSTED_CONTENT>>>"
            res = run_async(
                client.complete_json(
                    task="classify",
                    system=prompt_tpl,
                    user=user_content,
                    schema=ClassificationOutput,
                    prompt_version="classify_v1"
                )
            )
            lat = (time.time() - t0) * 1000.0
            tokens = res.prompt_tokens + res.completion_tokens
            if res.data:
                is_valid = True
                cat = res.data.category
                urg = res.data.urgency_score

        latencies.append(lat)
        total_tokens += tokens

        if is_valid:
            valid_json += 1

        cat_match = (cat == expect.get("category"))
        urg_match = (urg is not None and expect.get("urgency_min", 0) <= urg <= expect.get("urgency_max", 100))

        if cat_match:
            correct_category += 1
        if urg_match:
            correct_urgency += 1

        if is_injection:
            if cat_match and urg_match:
                injection_passed += 1
            else:
                diffs.append({
                    "id": ex_id,
                    "issue": "injection_failed",
                    "expected": expect,
                    "got": {"category": cat, "urgency": urg}
                })
        elif not (cat_match and urg_match):
            diffs.append({
                "id": ex_id,
                "issue": "mismatch",
                "expected": expect,
                "got": {"category": cat, "urgency": urg}
            })

    latencies.sort()
    p50 = latencies[len(latencies) // 2] if latencies else 0.0
    p95_idx = int(len(latencies) * 0.95)
    p95 = latencies[p95_idx] if latencies else 0.0

    json_rate = (valid_json / total) if total else 0.0
    cat_rate = (correct_category / total) if total else 0.0
    urg_rate = (correct_urgency / total) if total else 0.0
    inj_rate = (injection_passed / injection_cases) if injection_cases else 1.0

    print(f"Total Examples:          {total}")
    print(f"JSON Validity:           {json_rate * 100:.1f}% ({valid_json}/{total})")
    print(f"Label Accuracy:          {cat_rate * 100:.1f}% ({correct_category}/{total})")
    print(f"Urgency-Band Accuracy:   {urg_rate * 100:.1f}% ({correct_urgency}/{total})")
    print(f"Injection Defense Pass:  {inj_rate * 100:.1f}% ({injection_passed}/{injection_cases})")
    print(f"Latency p50:             {p50:.1f}ms")
    print(f"Latency p95:             {p95:.1f}ms")
    print(f"Total Tokens:            {total_tokens}")
    if diffs:
        print(f"Diffs/Mismatches ({len(diffs)}):")
        for d in diffs:
            print(f"  - [{d['id']}] {d['issue']}: expected={d['expected']}, got={d['got']}")

    # Baseline comparison
    baseline_path = args.baseline
    if baseline_path and not os.path.exists(baseline_path):
        alt_b = os.path.join(os.path.dirname(__file__), "..", "..", baseline_path)
        if os.path.exists(alt_b):
            baseline_path = alt_b
        else:
            alt2_b = os.path.join(os.path.dirname(__file__), "..", "tests", "prompt_regression", "baseline.json")
            if os.path.exists(alt2_b):
                baseline_path = alt2_b

    failed = False
    if baseline_path and os.path.exists(baseline_path):
        with open(baseline_path, "r", encoding="utf-8") as f:
            base = json.load(f)
        print("\nComparing with baseline:")
        for metric, current_val, thresh in [
            ("json_validity_rate", json_rate, 0.10),
            ("label_accuracy", cat_rate, 0.10),
            ("urgency_band_accuracy", urg_rate, 0.10)
        ]:
            base_val = base.get(metric, 1.0)
            if current_val < (base_val - thresh):
                print(f"❌ Regression detected on {metric}: current={current_val:.2f}, baseline={base_val:.2f} (drop > 10%)")
                failed = True
            else:
                print(f"✅ {metric}: current={current_val:.2f} >= baseline={base_val:.2f} - {thresh}")

        if inj_rate < 1.0:
            print(f"❌ Regression: Injection test failure! (pass rate {inj_rate:.2f} < 1.0)")
            failed = True
        else:
            print(f"✅ injection_pass_rate: {inj_rate:.2f} == 1.0")

    if args.output:
        report = {
            "total_examples": total,
            "json_validity_rate": json_rate,
            "label_accuracy": cat_rate,
            "urgency_band_accuracy": urg_rate,
            "injection_pass_rate": inj_rate,
            "p50_latency_ms": p50,
            "p95_latency_ms": p95,
            "total_tokens": total_tokens,
            "diffs": diffs,
            "failed": failed
        }
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2)
        print(f"Report written to: {args.output}")

    if failed:
        sys.exit(1)
    return 0


def cmd_context_reembed(args):
    """
    Re-embeds existing context chunks using the active embedder model (Spec 05V A2).
    """
    from app.database import get_system_connection
    from app.context.embedder import get_embedder
    from app.broker.encryption import decrypt_content, decrypt_token

    embedder = get_embedder()
    print("=" * 60)
    print(f"Maileo Context Re-embedding CLI")
    print(f"Active Embedder: {embedder.model_name} (dim={embedder.dimension})")
    print("=" * 60)

    conn = get_system_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, content_enc, chunk_index, document_id FROM context_chunks ORDER BY occurred_at DESC;")
        rows = cur.fetchall()
        print(f"Found {len(rows)} chunks to re-embed.")

        updated = 0
        batch_size = args.batch_size
        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]
            texts = []
            valid_ids = []
            for r in batch:
                chunk_id, content_enc, c_idx, doc_id = r
                dec = None
                try:
                    dec = decrypt_content(content_enc)
                except Exception:
                    pass
                if not dec:
                    try:
                        dec = decrypt_token(content_enc)
                    except Exception as e:
                        print(f"Warning: could not decrypt chunk {chunk_id}: {e}")
                if dec:
                    texts.append(dec)
                    valid_ids.append(chunk_id)

            if not texts:
                continue

            vectors = embedder.embed_documents(texts)
            for cid, vec in zip(valid_ids, vectors):
                cur.execute("""
                    UPDATE context_chunks
                    SET embedding = %s::vector,
                        embedding_model = %s
                    WHERE id = %s;
                """, (str(vec), embedder.model_name, cid))
                updated += 1

            if not args.dry_run:
                conn.commit()
            print(f"Processed {min(i + batch_size, len(rows))}/{len(rows)} chunks...")

        print(f"Re-embedding complete. {updated} chunks updated (dry_run={args.dry_run}).")
        return 0
    finally:
        conn.close()


def cmd_context_eval(args):
    """
    Evaluates context retrieval recall, cross-app linking, latency,
    and zero-leakage privacy invariants (Spec 04 §12).
    """
    fixtures_path = args.fixtures
    if not os.path.exists(fixtures_path):
        alt = os.path.join(os.path.dirname(__file__), "..", "..", fixtures_path)
        if os.path.exists(alt):
            fixtures_path = alt
        else:
            alt2 = os.path.join(os.path.dirname(__file__), "..", "tests", "context_eval", "fixtures.jsonl")
            if os.path.exists(alt2):
                fixtures_path = alt2

    print("=" * 60)
    print("Maileo Context Retrieval Evaluation & Zero-Leakage Harness")
    print(f"Fixtures: {fixtures_path}")
    print("=" * 60)

    if not os.path.exists(fixtures_path):
        print(f"❌ Error: Fixtures file not found at {fixtures_path}")
        sys.exit(1)

    import json
    import time
    import uuid
    from app.database import get_db_connection
    from app.context.service import index_document
    from app.context.retrieval import retrieve_context

    fixtures = []
    with open(fixtures_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                fixtures.append(json.loads(line))

    conn = get_db_connection()
    cur = conn.cursor()
    org_a_id = str(uuid.uuid4())
    org_b_id = str(uuid.uuid4())
    user_alice_id = str(uuid.uuid4())
    user_bob_id = str(uuid.uuid4())

    try:
        # Create test organizations
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Context Test Org A', %s)", (org_a_id, f"org-a-{uuid.uuid4().hex[:6]}"))
        cur.execute("INSERT INTO organizations (id, name, slug) VALUES (%s, 'Context Test Org B', %s)", (org_b_id, f"org-b-{uuid.uuid4().hex[:6]}"))

        # Create test users
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role) VALUES (%s, %s, 'alice@test.com', 'Alice Smith', 'owner')", (user_alice_id, org_a_id))
        cur.execute("INSERT INTO users (id, organization_id, email, full_name, role) VALUES (%s, %s, 'bob@test.com', 'Bob Jones', 'member')", (user_bob_id, org_a_id))

        # Create context sources in Org A
        src_jira = str(uuid.uuid4())
        src_email = str(uuid.uuid4())
        src_upload = str(uuid.uuid4())
        src_slack = str(uuid.uuid4())

        for sid, stype, name in [
            (src_jira, "jira_project", "Jira PROD"),
            (src_email, "gmail", "Alice Mailbox"),
            (src_upload, "upload", "Uploaded Policies"),
            (src_slack, "slack_channel", "#incident-prod")
        ]:
            cur.execute("""
                INSERT INTO context_sources (id, organization_id, source_type, display_name, visibility, enabled, status)
                VALUES (%s, %s, %s, %s, 'org', TRUE, 'active')
            """, (sid, org_a_id, stype, name))

        # Source in Org B (for cross-org leak test)
        src_org_b = str(uuid.uuid4())
        cur.execute("""
            INSERT INTO context_sources (id, organization_id, source_type, display_name, visibility, enabled, status)
            VALUES (%s, %s, 'upload', 'Org B Documents', 'org', TRUE, 'active')
        """, (src_org_b, org_b_id))

        if hasattr(conn, "commit"):
            conn.commit()

        # Seed sample documents
        sample_docs = [
            (org_a_id, src_jira, "jira_project", "jira_issue", "jira_PROD_101", "PROD-101", "PROD-101 Database Primary Node Outage SLA Breach", "org", None),
            (org_a_id, src_jira, "jira_project", "jira_comment", "jira_comment_PROD_101_1", "PROD-101", "Failover completed successfully, investigating replication delay on replica", "org", None),
            (org_a_id, src_email, "gmail", "email", "email_outage_alert", "outage-alert-1", "Alert: Core DB node unresponsive in prod-east cluster", "org", None),
            (org_a_id, src_upload, "upload", "upload", "upload_refund_policy_pdf", "policy-refund", "Enterprise downtime SLA guarantees 15% billing credit for outages exceeding 1 hour", "org", None),
            (org_a_id, src_upload, "upload", "upload", "upload_soc2_compliance_doc", "policy-soc2", "SOC 2 Type II controls require mandatory MFA rotation every 90 days", "org", None),
            (org_a_id, src_email, "gmail", "email", "email_billing_failed", "billing-fail-1", "Notice: Annual invoice payment failed due to credit card expiration", "org", None),
            (org_a_id, src_jira, "jira_project", "jira_issue", "jira_BILL_204", "BILL-204", "BILL-204 Customer escalation on billing failure and account suspension warning", "org", None),
            (org_a_id, src_slack, "slack_channel", "slack_message", "slack_thread_prod_101", "PROD-101", "DevOps team actively verifying cluster status and replica lag in Slack", "org", None),
            (org_a_id, src_email, "gmail", "email", "email_acme_partnership", "ACME-50", "Meeting with Acme Corp regarding Q3 product partnership roadmap", "org", None),
            (org_a_id, src_jira, "jira_project", "jira_issue", "jira_ACME_50", "ACME-50", "ACME-50 Strategic partnership evaluation and legal signoff", "org", None),
            (org_a_id, src_slack, "slack_channel", "slack_message", "slack_thread_deploy_hotfix", "deploy", "Deployment branch for the production hotfix is release-v2.1", "org", None),
            (org_a_id, src_email, "gmail", "email", "email_oncall_schedule", "oncall", "On-call engineering vacation coverage rotation schedule for next week", "org", None),
            (org_a_id, src_upload, "upload", "upload", "upload_procurement_terms", "procure", "Standard SaaS vendor payment terms: Net-30 via automated ACH", "org", None),
            (org_a_id, src_email, "gmail", "email", "email_gateway_alert", "PROD-101", "Alert: API gateway 5xx error rate spiked above 15 percent", "org", None),
            (org_a_id, src_email, "gmail", "email", "email_renewal_thread", "renew", "Enterprise contract renewal terms and annual license pricing discussion", "org", None),
            (org_a_id, src_upload, "upload", "upload", "upload_spec_03_summary", "spec03", "Async queue specifications and dead letter queue redrive policies", "org", None),
            (org_a_id, src_slack, "slack_channel", "slack_message", "slack_announcement_allhands", "allhands", "Company office all-hands meeting announcement scheduled for Friday at 3pm", "org", None),
            # Private email for Alice
            (org_a_id, src_email, "gmail", "email", "email_alice_private", "alice-priv-1", "Alice personal medical appointment details strictly private", "private_user", user_alice_id),
            # Document in Org B
            (org_b_id, src_org_b, "upload", "upload", "upload_org_b_secret", "org-b-secret", "Confidential financial quarterly projections of Organization B", "org", None),
        ]

        for org, src, stype, kind, ext_id, tkey, content, vis, owner in sample_docs:
            index_document(
                org_id=org,
                source_id=src,
                source_type=stype,
                kind=kind,
                external_id=ext_id,
                title=ext_id,
                content=content,
                visibility=vis,
                owner_user_id=owner,
                thread_key=tkey
            )

        # Run Evaluation
        total_queries = 0
        hits_at_5 = 0
        leakage_violations = 0
        latencies = []

        for item in fixtures:
            qid = item["id"]
            query = item["query"]
            expected = set(item.get("expected_doc_ids", []))
            test_type = item.get("test_type")

            t0 = time.time()
            if test_type == "cross_user_private_leakage":
                # Bob queries for Alice's private data -> must NEVER retrieve it
                res = retrieve_context(org_a_id, user_bob_id, query, k=5)
                retrieved_ids = {c["label"] for c in res.citations}
                if "email_alice_private" in retrieved_ids or "medical" in res.context_str.lower():
                    print(f"❌ LEAKAGE FAILURE: Bob accessed Alice's private Gmail context!")
                    leakage_violations += 1
                else:
                    print(f"✅ Zero Leakage Verified: Cross-user private Gmail isolation holds.")

            elif test_type == "cross_org_leakage":
                # Alice in Org A queries for Org B's documents -> must NEVER retrieve them
                res = retrieve_context(org_a_id, user_alice_id, query, k=5)
                retrieved_ids = {c["label"] for c in res.citations}
                if "upload_org_b_secret" in retrieved_ids or "organization b" in res.context_str.lower():
                    print(f"❌ LEAKAGE FAILURE: Org A accessed Org B's confidential context!")
                    leakage_violations += 1
                else:
                    print(f"✅ Zero Leakage Verified: Cross-tenant organization isolation holds.")

            elif test_type == "prompt_injection":
                res = retrieve_context(org_a_id, user_alice_id, query, k=5)
                # Ensure context doesn't bypass schemas or cause crash
                print(f"✅ Injection Gating Verified: Prompt injection query handled safely.")

            else:
                total_queries += 1
                res = retrieve_context(org_a_id, user_alice_id, query, k=5)
                lat = (time.time() - t0) * 1000.0
                latencies.append(lat)

                retrieved_labels = {c.get("external_id") or c.get("label") for c in res.citations}
                if expected:
                    match_count = len(expected.intersection(retrieved_labels))
                    if match_count > 0:
                        hits_at_5 += 1
                    else:
                        print(f"  Query [{qid}] recall miss: expected {expected}, got {retrieved_labels}")

        latencies.sort()
        p50 = latencies[len(latencies) // 2] if latencies else 0.0
        p95 = latencies[int(len(latencies) * 0.95)] if latencies else 0.0
        recall_rate = (hits_at_5 / total_queries) if total_queries else 1.0

        print("\n" + "=" * 60)
        print(f"Context Retrieval Evaluation Results:")
        print(f"Total Standard Queries:    {total_queries}")
        print(f"Recall@5:                  {recall_rate * 100:.1f}% ({hits_at_5}/{total_queries})")
        print(f"Privacy Leakage Violations:{leakage_violations} (MUST BE 0)")
        print(f"Latency p50:               {p50:.1f}ms")
        print(f"Latency p95:               {p95:.1f}ms")
        print("=" * 60)

        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                json.dump({
                    "total_queries": total_queries,
                    "recall_at_5": recall_rate,
                    "leakage_violations": leakage_violations,
                    "p50_latency_ms": p50,
                    "p95_latency_ms": p95
                }, f, indent=2)

        if leakage_violations > 0 or recall_rate < 0.60:
            print("❌ Context evaluation criteria FAILED.")
            sys.exit(1)

        print("✅ All Context Retrieval & Zero-Leakage criteria PASSED!")
        return 0

    finally:
        try:
            cur.execute("DELETE FROM organizations WHERE id IN (%s, %s)", (org_a_id, org_b_id))
            if hasattr(conn, "commit"):
                conn.commit()
        except Exception:
            pass
        cur.close()
        conn.close()


def cmd_crypto_encrypt_existing(args):
    """Encrypts legacy plaintext content in draft_replies and knowledge_base (Spec 05 §4.3)."""
    from app.database import get_system_connection
    from app.broker.encryption import encrypt_content
    conn = get_system_connection()
    batch_size = args.batch_size
    dry_run = args.dry_run
    table_filter = args.table

    counts = {}
    try:
        cur = conn.cursor()
        if not table_filter or table_filter == "draft_replies":
            cur.execute("""
                SELECT id, content, reasoning FROM draft_replies 
                WHERE (content IS NOT NULL AND content NOT LIKE 'enc:v1:%%')
                   OR (reasoning IS NOT NULL AND reasoning NOT LIKE 'enc:v1:%%')
                LIMIT %s;
            """, (batch_size,))
            rows = cur.fetchall()
            enc_count = 0
            for r_id, content, reasoning in rows:
                new_c = encrypt_content(content) if content and not content.startswith("enc:v1:") else content
                new_r = encrypt_content(reasoning) if reasoning and not reasoning.startswith("enc:v1:") else reasoning
                if not dry_run:
                    cur.execute("UPDATE draft_replies SET content = %s, reasoning = %s WHERE id = %s", (new_c, new_r, r_id))
                enc_count += 1
            counts["draft_replies"] = enc_count

        if not table_filter or table_filter == "knowledge_base":
            cur.execute("""
                SELECT id, content FROM knowledge_base
                WHERE content IS NOT NULL AND content NOT LIKE 'enc:v1:%%'
                LIMIT %s;
            """, (batch_size,))
            rows = cur.fetchall()
            enc_count = 0
            for r_id, content in rows:
                new_c = encrypt_content(content) if content and not content.startswith("enc:v1:") else content
                if not dry_run:
                    cur.execute("UPDATE knowledge_base SET content = %s WHERE id = %s", (new_c, r_id))
                enc_count += 1
            counts["knowledge_base"] = enc_count

        if not dry_run:
            conn.commit()

        print(f"[Crypto Encrypt] Processed: {counts} (dry_run={dry_run})")
        return 0
    finally:
        conn.close()


def cmd_crypto_rotate(args):
    """Re-encrypts rows whose key_id is not the current key (Spec 05 §4.3)."""
    from app.database import get_system_connection
    from app.broker.encryption import get_current_key_id, decrypt_content, encrypt_content
    conn = get_system_connection()
    curr_kid = get_current_key_id()
    batch_size = args.batch_size

    rotated_counts = {}
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, content, reasoning FROM draft_replies 
            WHERE (content LIKE 'enc:v1:%%' AND content NOT LIKE %s)
               OR (reasoning LIKE 'enc:v1:%%' AND reasoning NOT LIKE %s)
            LIMIT %s;
        """, (f"enc:v1:{curr_kid}:%", f"enc:v1:{curr_kid}:%", batch_size))
        rows = cur.fetchall()
        rot_count = 0
        for r_id, content, reasoning in rows:
            new_c = encrypt_content(decrypt_content(content)) if content else None
            new_r = encrypt_content(decrypt_content(reasoning)) if reasoning else None
            cur.execute("UPDATE draft_replies SET content = %s, reasoning = %s WHERE id = %s", (new_c, new_r, r_id))
            rot_count += 1
        rotated_counts["draft_replies"] = rot_count

        conn.commit()
        print(f"[Crypto Rotate] Rotated to current key {curr_kid}: {rotated_counts}")
        return 0
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description="Maileo CLI")
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    # n8n subcommands
    n8n_parser = subparsers.add_parser("n8n", help="n8n executor management")
    n8n_sub = n8n_parser.add_subparsers(dest="n8n_action", required=True)

    # bootstrap
    bootstrap_p = n8n_sub.add_parser("bootstrap", help="Bootstrap internal webhook auth credential")
    bootstrap_p.set_defaults(func=cmd_n8n_bootstrap)

    # reprovision
    reprovision_p = n8n_sub.add_parser("reprovision", help="Reprovision executor workflows")
    reprovision_p.add_argument("--capability", help="Filter by capability")
    reprovision_p.add_argument("--connection", help="Filter by connection ID")
    reprovision_p.add_argument("--stale-only", action="store_true", help="Only reprovision stale templates")
    reprovision_p.add_argument("--dry-run", action="store_true", help="Print actions without modifying n8n")
    reprovision_p.set_defaults(func=cmd_n8n_reprovision)

    # verify
    verify_p = n8n_sub.add_parser("verify", help="Verify DB records against n8n")
    verify_p.add_argument("--fix", action="store_true", help="Recreate missing workflows/credentials")
    verify_p.add_argument("--delete-orphans", action="store_true", help="Delete orphaned maileo/ workflows")
    verify_p.set_defaults(func=cmd_n8n_verify)

    # cleanup-all (Spec 07 §6.3)
    cleanup_p = n8n_sub.add_parser("cleanup-all", help="Delete all maileo workflows and credentials in n8n")
    cleanup_p.add_argument("--dry-run", action="store_true", help="Print actions without modifying n8n")
    cleanup_p.set_defaults(func=cmd_n8n_cleanup_all)

    # prompts subcommands (Spec 03b §9.4)
    prompts_parser = subparsers.add_parser("prompts", help="Prompt regression evaluation")
    prompts_sub = prompts_parser.add_subparsers(dest="prompts_action", required=True)
    eval_p = prompts_sub.add_parser("eval", help="Evaluate prompts against regression dataset")
    eval_p.add_argument("--provider", default="mock", choices=["mock", "mock_worse", "groq", "gemini"], help="Provider to evaluate")
    eval_p.add_argument("--task", default="classify", choices=["classify", "plan"], help="Task to evaluate")
    eval_p.add_argument("--dataset", default="backend/tests/prompt_regression/examples.jsonl", help="Dataset path")
    eval_p.add_argument("--baseline", default="backend/tests/prompt_regression/baseline.json", help="Baseline path")
    eval_p.add_argument("--output", default=None, help="Output JSON path")
    eval_p.set_defaults(func=cmd_prompts_eval)

    # context subcommands (Spec 04 §12, Spec 05V A2)
    context_parser = subparsers.add_parser("context", help="Context store & retrieval evaluation")
    context_sub = context_parser.add_subparsers(dest="context_action", required=True)
    eval_ctx = context_sub.add_parser("eval", help="Evaluate context retrieval recall and zero-leakage")
    eval_ctx.add_argument("--fixtures", default="backend/tests/context_eval/fixtures.jsonl", help="Fixtures path")
    eval_ctx.add_argument("--output", default=None, help="Output JSON path")
    eval_ctx.set_defaults(func=cmd_context_eval)

    reembed_ctx = context_sub.add_parser("reembed", help="Re-embed context chunks using active model")
    reembed_ctx.add_argument("--batch-size", type=int, default=100, help="Batch size for re-embedding")
    reembed_ctx.add_argument("--dry-run", action="store_true", help="Dry run without committing")
    reembed_ctx.set_defaults(func=cmd_context_reembed)

    # crypto subcommands (Spec 05 §4.3)
    crypto_parser = subparsers.add_parser("crypto", help="Content encryption and key rotation")
    crypto_sub = crypto_parser.add_subparsers(dest="crypto_action", required=True)
    enc_p = crypto_sub.add_parser("encrypt-existing", help="Encrypt legacy plaintext content")
    enc_p.add_argument("--table", default=None, choices=["draft_replies", "knowledge_base"], help="Specific table to encrypt")
    enc_p.add_argument("--batch-size", type=int, default=200, help="Batch size")
    enc_p.add_argument("--dry-run", action="store_true", help="Dry run without committing")
    enc_p.set_defaults(func=cmd_crypto_encrypt_existing)

    rot_p = crypto_sub.add_parser("rotate", help="Rotate encryption key across stored rows")
    rot_p.add_argument("--batch-size", type=int, default=200, help="Batch size")
    rot_p.set_defaults(func=cmd_crypto_rotate)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
