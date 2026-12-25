import http.server
import threading
import time
import json
import requests

received_headers = []

class EchoHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length)
        auth_header = self.headers.get('X-Maileo-Key', 'MISSING')
        received_headers.append(auth_header)
        print(f"[Echo Server] Received request with X-Maileo-Key: {auth_header}")
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{"status": "ok"}')

    def log_message(self, format, *args):
        pass

def start_server():
    server = http.server.HTTPServer(('0.0.0.0', 8088), EchoHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server

def test_swap_with_echo():
    server = start_server()
    print("[Echo Server] Started on 0.0.0.0:8088")

    N8N_BASE_URL = "http://localhost:5678"
    API_KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI2MWI3ZmY5ZS1kNGI5LTQ1MDMtYTRkYS03MDQ0OGE5MzE4MDYiLCJpc3MiOiJuOG4iLCJqdGkiOiIyNTgzODJmNS0yYThmLTQwNGUtOWIxOC00NjhiNjA3ZmQ2YjUiLCJpYXQiOjE3OTMzNjEwMjYsImF1ZCI6InB1YmxpYy1hcGkifQ.6fDotqCiEzjir2_KPBmrdl8oSFRv9AZ_74PjEkMyFrE"
    HEADERS = {"X-N8N-API-KEY": API_KEY, "Content-Type": "application/json"}

    # 1. Create Credential with Value Alpha
    cred_res = requests.post(f"{N8N_BASE_URL}/api/v1/credentials", headers=HEADERS, json={
        "name": "Echo_Cred_Swap",
        "type": "httpHeaderAuth",
        "data": {"name": "X-Maileo-Key", "value": "TOKEN_ALPHA_111"}
    }).json()
    cred_id = cred_res.get("id") or cred_res.get("data", {}).get("id")
    print(f"[Test] Created Credential: ID={cred_id}, Value=TOKEN_ALPHA_111")

    # 2. Create Workflow sending HTTP request to host.docker.internal:8088
    webhook_path = f"echo-swap-{int(time.time())}"
    wf_res = requests.post(f"{N8N_BASE_URL}/api/v1/workflows", headers=HEADERS, json={
        "name": f"Echo_Swap_WF_{int(time.time())}",
        "nodes": [
            {
                "parameters": {"httpMethod": "POST", "path": webhook_path, "responseMode": "lastNode"},
                "name": "Webhook",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [250, 300],
                "webhookId": webhook_path
            },
            {
                "parameters": {
                    "method": "POST",
                    "url": "http://host.docker.internal:8088/echo",
                    "authentication": "genericCredentialType",
                    "genericAuthType": "httpHeaderAuth",
                    "options": {}
                },
                "name": "HTTP Request",
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [500, 300],
                "credentials": {
                    "httpHeaderAuth": {"id": str(cred_id), "name": "Echo_Cred_Swap"}
                }
            }
        ],
        "connections": {
            "Webhook": {"main": [[{"node": "HTTP Request", "type": "main", "index": 0}]]}
        },
        "settings": {"executionOrder": "v1"}
    }).json()
    wf_id = wf_res.get("id") or wf_res.get("data", {}).get("id")
    print(f"[Test] Created Workflow: ID={wf_id}")

    # Activate
    requests.post(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}/activate", headers=HEADERS)
    print(f"[Test] Activated Workflow {wf_id}. Waiting 2s for webhook registration...")
    time.sleep(2)

    # Trigger #1
    r1 = requests.post(f"{N8N_BASE_URL}/webhook/{webhook_path}", json={"call": 1})
    print(f"[Test] Call 1 Status: {r1.status_code}")

    # SWAP CREDENTIAL WITHOUT DEACTIVATING WORKFLOW
    print("\n[Test] SWAPPING CREDENTIAL VALUE TO 'TOKEN_BETA_222' VIA PATCH...")
    patch_res = requests.patch(f"{N8N_BASE_URL}/api/v1/credentials/{cred_id}", headers=HEADERS, json={
        "name": "Echo_Cred_Swap",
        "data": {"name": "X-Maileo-Key", "value": "TOKEN_BETA_222"}
    })
    print(f"[Test] PATCH status: {patch_res.status_code}")
    time.sleep(1)

    # Trigger #2
    r2 = requests.post(f"{N8N_BASE_URL}/webhook/{webhook_path}", json={"call": 2})
    print(f"[Test] Call 2 Status: {r2.status_code}")

    print("\n" + "="*60)
    print(f"Headers captured by echo server: {received_headers}")
    print("="*60)

    # Cleanup
    requests.post(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}/deactivate", headers=HEADERS)
    requests.delete(f"{N8N_BASE_URL}/api/v1/workflows/{wf_id}", headers=HEADERS)
    requests.delete(f"{N8N_BASE_URL}/api/v1/credentials/{cred_id}", headers=HEADERS)
    server.shutdown()
    print("[Test] Cleanup complete.")

if __name__ == "__main__":
    test_swap_with_echo()
