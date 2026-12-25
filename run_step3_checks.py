import os
import sys
import time
import json
import subprocess
import requests

N8N_BASE_URL = "http://localhost:5678"
API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2MWI3ZmY5ZS1kNGI5LTQ1MDMtYTRkYS03MDQ0OGE5MzE4MDYiLCJpc3MiOiJuOG4iLCJqdGkiOiIyNTgzODJmNS0yYThmLTQwNGUtOWIxOC00NjhiNjA3ZmQ2YjUiLCJpYXQiOjE3OTMzNjEwMjYsImF1ZCI6InB1YmxpYy1hcGkifQ.6fDotqCiEzjir2_KPBmrdl8oSFRv9AZ_74PjEkMyFrE"

HEADERS = {
    "X-N8N-API-KEY": API_KEY,
    "Content-Type": "application/json"
}

def get_container_stats(container_name="n8ncontainer"):
    cmd = f'docker stats --no-stream --format "{{{{.Name}}}}\t{{{{.MemUsage}}}}\t{{{{.MemPerc}}}}\t{{{{.CPUPerc}}}}" {container_name}'
    out = subprocess.check_output(cmd, shell=True, text=True).strip()
    parts = out.split("\t")
    if len(parts) >= 2:
        return parts[1]  # MemUsage, e.g. "412.3MiB / 11.29GiB"
    return out

def run_credential_swap_test():
    print("\n" + "="*70)
    print("STEP 3A: n8n Credential Swap Test (Without Reactivation)")
    print("="*70)

    # 1. Create a credential in n8n
    cred_payload = {
        "name": "Maileo_Swap_Test_Cred",
        "type": "httpHeaderAuth",
        "data": {
            "name": "X-Maileo-Key",
            "value": "initial_secret_value_alpha"
        }
    }
    r = requests.post(f"{N8N_BASE_URL}/api/v1/credentials", headers=HEADERS, json=cred_payload)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Failed to create credential: {r.status_code} {r.text}")
    cred_data = r.json()
    cred_id = cred_data.get("id") or cred_data.get("data", {}).get("id")
    print(f"[1] Created Credential: ID={cred_id}, Value='initial_secret_value_alpha'")

    # 2. Create a workflow that uses this credential in an HTTP Request node
    # The workflow listens on a webhook and responds with the received/evaluated output
    webhook_path = f"maileo-swap-test-{int(time.time())}"
    workflow_payload = {
        "name": f"Credential_Swap_Test_Workflow_{int(time.time())}",
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": webhook_path,
                    "responseMode": "lastNode",
                    "options": {}
                },
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [250, 300],
                "webhookId": webhook_path
            },
            {
                "parameters": {
                    "method": "POST",
                    "url": f"{N8N_BASE_URL}/webhook-test-echo",
                    "authentication": "genericCredentialType",
                    "genericAuthType": "httpHeaderAuth",
                    "sendBody": True,
                    "specifyBody": "json",
                    "jsonBody": "={{ { \"received\": $json } }}",
                    "options": {}
                },
                "name": "HTTP Request With Credential",
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [500, 300],
                "credentials": {
                    "httpHeaderAuth": {
                        "id": str(cred_id),
                        "name": "Maileo_Swap_Test_Cred"
                    }
                }
            }
        ],
        "connections": {
            "Webhook": {
                "main": [
                    [
                        {
                            "node": "HTTP Request With Credential",
                            "type": "main",
                            "index": 0
                        }
                    ]
                ]
            }
        },
        "settings": {
            "executionOrder": "v1"
        }
    }

    r = requests.post(f"{N8N_BASE_URL}/api/v1/workflows", headers=HEADERS, json=workflow_payload)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"Failed to create workflow: {r.status_code} {r.text}")
    wf_data = r.json()
    wf_id = wf_data.get("id") or wf_data.get("data", {}).get("id")
    print(f"[2] Created Workflow: ID={wf_id}, WebhookPath='{webhook_path}'")

    # 3. Activate the workflow
    r = requests.post(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}/activate", headers=HEADERS)
    print(f"[3] Activated Workflow {wf_id}: status={r.status_code}")

    # 4. Trigger Webhook Execution #1
    test_payload_1 = {"test_call": 1, "timestamp": time.time()}
    webhook_url = f"{N8N_BASE_URL}/webhook/{webhook_path}"
    print(f"[4] Triggering Webhook 1 at {webhook_url}...")
    try:
        r1 = requests.post(webhook_url, json=test_payload_1, timeout=5.0)
        res1_status = r1.status_code
        res1_text = r1.text[:200]
    except Exception as e:
        res1_status = "Connection/Timeout"
        res1_text = str(e)
    print(f"    Execution 1 Result: Status={res1_status}, Body={res1_text}")

    # Inspect execution log in n8n
    time.sleep(1)
    r_exec = requests.get(f"{N8N_BASE_URL}/api/v1/executions?workflowId={wf_id}&limit=1", headers=HEADERS)
    exec_1_id = None
    if r_exec.status_code == 200 and r_exec.json().get("data"):
        exec_1 = r_exec.json()["data"][0]
        exec_1_id = exec_1["id"]
        print(f"    Execution 1 Record in n8n: ID={exec_1_id}, Status={exec_1.get('status')}")

    # 5. SWAP CREDENTIAL WITHOUT DEACTIVATING WORKFLOW
    print("\n[5] SWAPPING CREDENTIAL IN n8n VIA API WITHOUT DEACTIVATION...")
    swap_payload = {
        "name": "Maileo_Swap_Test_Cred",
        "data": {
            "name": "X-Maileo-Key",
            "value": "swapped_secret_value_omega"
        }
    }
    r_patch = requests.patch(f"{N8N_BASE_URL}/api/v1/credentials/{cred_id}", headers=HEADERS, json=swap_payload)
    print(f"    PATCH /api/v1/credentials/{cred_id}: status={r_patch.status_code}")
    if r_patch.status_code not in (200, 204):
        print(f"    PATCH Failed: {r_patch.text}")

    # 6. Trigger Webhook Execution #2 WITHOUT WORKFLOW REACTIVATION
    test_payload_2 = {"test_call": 2, "timestamp": time.time()}
    print(f"\n[6] Triggering Webhook 2 at {webhook_url} (without reactivation)...")
    try:
        r2 = requests.post(webhook_url, json=test_payload_2, timeout=5.0)
        res2_status = r2.status_code
        res2_text = r2.text[:200]
    except Exception as e:
        res2_status = "Connection/Timeout"
        res2_text = str(e)
    print(f"    Execution 2 Result: Status={res2_status}, Body={res2_text}")

    time.sleep(1)
    r_exec2 = requests.get(f"{N8N_BASE_URL}/api/v1/executions?workflowId={wf_id}&limit=2", headers=HEADERS)
    exec_2_id = None
    if r_exec2.status_code == 200 and r_exec2.json().get("data"):
        exec_2 = r_exec2.json()["data"][0]
        exec_2_id = exec_2["id"]
        print(f"    Execution 2 Record in n8n: ID={exec_2_id}, Status={exec_2.get('status')}")

    # Deactivate and clean up test workflow & credential
    requests.post(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}/deactivate", headers=HEADERS)
    requests.delete(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}", headers=HEADERS)
    requests.delete(f"{N8N_BASE_URL}/api/v1/credentials/{cred_id}", headers=HEADERS)
    print(f"[Cleanup] Cleaned up test workflow {wf_id} and credential {cred_id}")

    return {
        "cred_id": cred_id,
        "wf_id": wf_id,
        "exec_1_id": exec_1_id,
        "exec_2_id": exec_2_id,
        "patch_status": r_patch.status_code,
        "swap_success": r_patch.status_code in (200, 204)
    }

def run_memory_measurement_table():
    print("\n" + "="*70)
    print("STEP 3B: n8n 0/10/30/60 Active Workflows Memory Measurement Table")
    print("="*70)

    # Baseline 0 workflows
    time.sleep(2)
    mem_0 = get_container_stats("n8ncontainer")
    print(f"Baseline (0 active workflows): {mem_0}")

    created_wfs = []

    def create_and_activate_batch(count, start_idx):
        batch = []
        for i in range(start_idx, start_idx + count):
            wf_payload = {
                "name": f"Bench_Workflow_{i:03d}",
                "nodes": [
                    {
                        "parameters": {
                            "httpMethod": "POST",
                            "path": f"bench-hook-{i:03d}",
                            "responseMode": "onReceived",
                            "options": {}
                        },
                        "name": f"Webhook_{i:03d}",
                        "type": "n8n-nodes-base.webhook",
                        "typeVersion": 2,
                        "position": [250, 300],
                        "webhookId": f"bench-hook-{i:03d}"
                    }
                ],
                "connections": {},
                "settings": {"executionOrder": "v1"}
            }
            r = requests.post(f"{N8N_BASE_URL}/api/v1/workflows", headers=HEADERS, json=wf_payload)
            if r.status_code in (200, 201):
                wf_id = r.json().get("id") or r.json().get("data", {}).get("id")
                # activate
                r_act = requests.post(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}/activate", headers=HEADERS)
                batch.append(wf_id)
            else:
                print(f"Failed to create workflow {i}: {r.status_code} {r.text[:100]}")
        return batch

    # Target 1: 10 workflows
    print("\nProvisioning and activating up to 10 workflows...")
    created_wfs.extend(create_and_activate_batch(10, 1))
    time.sleep(5)
    mem_10 = get_container_stats("n8ncontainer")
    print(f"Tier 1 (10 active workflows): {mem_10}")

    # Target 2: 30 workflows (+20)
    print("\nProvisioning and activating up to 30 workflows (+20)...")
    created_wfs.extend(create_and_activate_batch(20, 11))
    time.sleep(5)
    mem_30 = get_container_stats("n8ncontainer")
    print(f"Tier 2 (30 active workflows): {mem_30}")

    # Target 3: 60 workflows (+30)
    print("\nProvisioning and activating up to 60 workflows (+30)...")
    created_wfs.extend(create_and_activate_batch(30, 31))
    time.sleep(5)
    mem_60 = get_container_stats("n8ncontainer")
    print(f"Tier 3 (60 active workflows): {mem_60}")

    # Clean up all created bench workflows
    print(f"\nCleaning up {len(created_wfs)} bench workflows...")
    for wf_id in created_wfs:
        try:
            requests.post(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}/deactivate", headers=HEADERS)
            requests.delete(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}", headers=HEADERS)
        except Exception:
            pass
    print("Cleanup complete.")

    return {
        "mem_0": mem_0,
        "mem_10": mem_10,
        "mem_30": mem_30,
        "mem_60": mem_60,
        "total_tested": len(created_wfs)
    }

if __name__ == "__main__":
    swap_res = run_credential_swap_test()
    mem_res = run_memory_measurement_table()

    print("\n" + "="*70)
    print("FINAL SUMMARY FOR STEP 3 REPORTING")
    print("="*70)
    print("Credential Swap Test:", json.dumps(swap_res, indent=2))
    print("Memory Table Results:", json.dumps(mem_res, indent=2))
