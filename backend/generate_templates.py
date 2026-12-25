import json
import os
from pathlib import Path

TEMPLATES_DIR = Path("n8n/templates")
TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)

CAPABILITY_CONFIGS = {
    "gmail": {"base_url": "https://gmail.googleapis.com"},
    "calendar": {"base_url": "https://www.googleapis.com"},
    "slack": {"base_url": "https://slack.com"},
    "jira": {"base_url": "__BASE_URL__"},
}

def make_template(name, base_url):
    return {
        "name": "__WORKFLOW_NAME__",
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": "__WEBHOOK_PATH__",
                    "authentication": "headerAuth",
                    "responseMode": "responseNode",
                    "options": {}
                },
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [240, 300],
                "id": "node-webhook",
                "name": "Webhook",
                "credentials": {
                    "httpHeaderAuth": {
                        "id": "__INTERNAL_AUTH_CRED_ID__",
                        "name": "Internal Webhook Secret"
                    }
                }
            },
            {
                "parameters": {
                    "method": "={{ $json.body.http.method }}",
                    "url": f"={base_url}{{{{ $json.body.http.path }}}}",
                    "authentication": "genericCredentialType",
                    "genericAuthType": "httpHeaderAuth",
                    "sendHeaders": False,
                    "sendQuery": "={{ Boolean($json.body.http.query && Object.keys($json.body.http.query).length > 0) }}",
                    "queryParameters": {
                        "parameters": []
                    },
                    "sendBody": "={{ Boolean($json.body.http.json) }}",
                    "specifyBody": "json",
                    "jsonBody": "={{ JSON.stringify($json.body.http.json || {}) }}",
                    "options": {
                        "neverError": True,
                        "response": {
                            "response": {
                                "fullResponse": True
                            }
                        },
                        "redirect": {
                            "redirect": {
                                "followRedirects": False
                            }
                        },
                        "timeout": 30000
                    }
                },
                "type": "n8n-nodes-base.httpRequest",
                "typeVersion": 4.2,
                "position": [480, 300],
                "id": "node-http",
                "name": "HTTP Request",
                "credentials": {
                    "httpHeaderAuth": {
                        "id": "__CREDENTIAL_ID__",
                        "name": "Provider Credential"
                    }
                }
            },
            {
                "parameters": {
                    "respondWith": "json",
                    "responseBody": "={{ JSON.stringify({ contract_version: '1.1', request_id: $node['Webhook'].json.body.request_id, platform_status: $json.statusCode || 200, platform_headers: { 'retry-after': ($json.headers && $json.headers['retry-after']) ? $json.headers['retry-after'] : null }, platform_body: $json.body }) }}",
                    "options": {}
                },
                "type": "n8n-nodes-base.respondToWebhook",
                "typeVersion": 1.1,
                "position": [720, 300],
                "id": "node-respond",
                "name": "Respond to Webhook"
            }
        ],
        "connections": {
            "Webhook": {
                "main": [
                    [
                        {
                            "node": "HTTP Request",
                            "type": "main",
                            "index": 0
                        }
                    ]
                ]
            },
            "HTTP Request": {
                "main": [
                    [
                        {
                            "node": "Respond to Webhook",
                            "type": "main",
                            "index": 0
                        }
                    ]
                ]
            }
        },
        "settings": {
            "executionOrder": "v1",
            "saveManualExecutions": False,
            "saveDataErrorExecution": "all",
            "saveDataSuccessExecution": "none"
        }
    }

for cap, cfg in CAPABILITY_CONFIGS.items():
    tmpl = make_template(cap, cfg["base_url"])
    path = TEMPLATES_DIR / f"{cap}_executor.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(tmpl, f, indent=2, sort_keys=True)
    print(f"Wrote {path}")
