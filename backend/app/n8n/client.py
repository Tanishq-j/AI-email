"""
n8n Public REST API Client (Spec 02 §10.3, §10.4)
=================================================

Handles:
- Credential lifecycle (create, update, delete, get)
- Workflow lifecycle (create, activate, deactivate, delete, get)
- Executor workflow provisioning (ensure_executor_workflow)
- Clean error mapping and rollback on provisioning failure
"""

import os
import secrets
import logging
import httpx
from typing import Dict, Any, Optional
import psycopg2
from psycopg2.extras import RealDictCursor
from app.database import get_db_connection
from app.n8n.templates import render_template, get_template_version

logger = logging.getLogger("maileo.n8n")

N8N_BASE_URL = (os.getenv("N8N_BASE_URL") or "http://localhost:5678").rstrip("/")
N8N_API_KEY = os.getenv("N8N_API_KEY", "")


class N8nError(Exception):
    """Base exception for n8n API failures."""
    def __init__(self, message: str, status_code: Optional[int] = None):
        super().__init__(message)
        self.status_code = status_code


class N8nUnavailable(N8nError):
    """Raised when n8n cannot be reached."""
    pass


class N8nClient:
    def __init__(self, base_url: str = None, api_key: str = None):
        self.base_url = (base_url or N8N_BASE_URL).rstrip("/")
        self.api_key = api_key or N8N_API_KEY
        self.headers = {
            "X-N8N-API-KEY": self.api_key,
            "Content-Type": "application/json"
        }

    def _get_client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, headers=self.headers, timeout=10.0)

    # ── Credential Operations ──────────────────────────────────────────────

    def create_credential(self, cred_type: str, name: str, data: Dict[str, Any]) -> str:
        """Create a credential in n8n and return its ID."""
        payload = {
            "name": name,
            "type": cred_type,
            "data": data
        }
        try:
            with self._get_client() as client:
                res = client.post("/api/v1/credentials", json=payload)
                if res.status_code >= 400:
                    raise N8nError(f"Failed to create credential: {res.status_code} {res.text}", res.status_code)
                return res.json()["data"]["id"] if "data" in res.json() else res.json()["id"]
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while creating credential: {e}")

    def update_credential(self, cred_id: str, name: str, data: Dict[str, Any]) -> None:
        """Update an existing credential's data in n8n."""
        payload = {
            "name": name,
            "data": data
        }
        try:
            with self._get_client() as client:
                res = client.patch(f"/api/v1/credentials/{cred_id}", json=payload)
                if res.status_code >= 400:
                    raise N8nError(f"Failed to update credential {cred_id}: {res.status_code} {res.text}", res.status_code)
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while updating credential: {e}")

    def get_credential(self, cred_id: str) -> Optional[Dict[str, Any]]:
        """Fetch credential metadata (without decrypted secrets)."""
        try:
            with self._get_client() as client:
                res = client.get(f"/api/v1/credentials/{cred_id}")
                if res.status_code == 404:
                    return None
                if res.status_code >= 400:
                    raise N8nError(f"Failed to get credential {cred_id}: {res.status_code}", res.status_code)
                return res.json().get("data", res.json())
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while getting credential: {e}")

    def delete_credential(self, cred_id: str) -> bool:
        """Delete a credential from n8n."""
        try:
            with self._get_client() as client:
                res = client.delete(f"/api/v1/credentials/{cred_id}")
                if res.status_code == 404:
                    return True
                if res.status_code >= 400:
                    raise N8nError(f"Failed to delete credential {cred_id}: {res.status_code}", res.status_code)
                return True
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while deleting credential: {e}")

    def list_credentials(self) -> list:
        """List all credentials from n8n."""
        try:
            with self._get_client() as client:
                res = client.get("/api/v1/credentials")
                if res.status_code >= 400:
                    return []
                data = res.json()
                return data.get("data", data) if isinstance(data, dict) else data
        except Exception:
            return []

    # ── Workflow Operations ────────────────────────────────────────────────

    def create_workflow(self, workflow_dict: Dict[str, Any]) -> str:
        """Create a workflow in n8n and return its ID."""
        try:
            with self._get_client() as client:
                res = client.post("/api/v1/workflows", json=workflow_dict)
                if res.status_code >= 400:
                    raise N8nError(f"Failed to create workflow: {res.status_code} {res.text}", res.status_code)
                return res.json()["data"]["id"] if "data" in res.json() else res.json()["id"]
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while creating workflow: {e}")

    def activate_workflow(self, workflow_id: str) -> None:
        """Activate a workflow in n8n."""
        try:
            with self._get_client() as client:
                res = client.post(f"/api/v1/workflows/{workflow_id}/activate")
                if res.status_code >= 400:
                    raise N8nError(f"Failed to activate workflow {workflow_id}: {res.status_code} {res.text}", res.status_code)
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while activating workflow: {e}")

    def deactivate_workflow(self, workflow_id: str) -> None:
        """Deactivate a workflow in n8n."""
        try:
            with self._get_client() as client:
                res = client.post(f"/api/v1/workflows/{workflow_id}/deactivate")
                if res.status_code in (404,):
                    return
                if res.status_code >= 400:
                    raise N8nError(f"Failed to deactivate workflow {workflow_id}: {res.status_code}", res.status_code)
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while deactivating workflow: {e}")

    def delete_workflow(self, workflow_id: str) -> bool:
        """Delete a workflow from n8n."""
        try:
            with self._get_client() as client:
                res = client.delete(f"/api/v1/workflows/{workflow_id}")
                if res.status_code == 404:
                    return True
                if res.status_code >= 400:
                    raise N8nError(f"Failed to delete workflow {workflow_id}: {res.status_code}", res.status_code)
                return True
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while deleting workflow: {e}")

    def get_workflow(self, workflow_id: str) -> Optional[Dict[str, Any]]:
        """Fetch workflow data from n8n."""
        try:
            with self._get_client() as client:
                res = client.get(f"/api/v1/workflows/{workflow_id}")
                if res.status_code == 404:
                    return None
                if res.status_code >= 400:
                    raise N8nError(f"Failed to get workflow {workflow_id}: {res.status_code}", res.status_code)
                return res.json().get("data", res.json())
        except httpx.RequestError as e:
            raise N8nUnavailable(f"n8n unreachable while getting workflow: {e}")

    def list_workflows(self) -> list:
        """List all workflows from n8n."""
        try:
            with self._get_client() as client:
                res = client.get("/api/v1/workflows")
                if res.status_code >= 400:
                    return []
                data = res.json()
                return data.get("data", data) if isinstance(data, dict) else data
        except Exception:
            return []


def get_internal_auth_credential_id(db_conn=None) -> str:
    """Retrieve the shared internal header auth credential ID from system_settings."""
    close_conn = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_conn = True
    try:
        cur = db_conn.cursor()
        cur.execute("SELECT value FROM system_settings WHERE key = 'internal_webhook_auth_cred_id'")
        row = cur.fetchone()
        if not row:
            raise RuntimeError("Internal auth credential not bootstrapped. Run 'python -m app.cli n8n bootstrap'.")
        return row[0]
    finally:
        if close_conn:
            db_conn.close()


def ensure_executor_workflow(
    conn: Dict[str, Any],
    capability: str,
    n8n_client: Optional[N8nClient] = None,
    db_conn=None
) -> Dict[str, Any]:
    """
    Ensure an active executor workflow exists in n8n for (conn['id'], capability) (Spec 02 §10.3).
    Idempotent. Cleans up on failure.
    """
    client = n8n_client or N8nClient()
    conn_id = str(conn["id"])
    org_id = str(conn["organization_id"])
    expected_version = get_template_version(capability)

    close_db = False
    if db_conn is None:
        db_conn = get_db_connection()
        close_db = True

    try:
        cur = db_conn.cursor(cursor_factory=RealDictCursor)
        cur.execute("""
            SELECT * FROM provisioned_workflows
            WHERE connection_id = %s AND capability = %s
        """, (conn_id, capability))
        existing_pw = cur.fetchone()

        if existing_pw and existing_pw["status"] == "active" and existing_pw["template_version"] == expected_version:
            # Check if workflow actually exists and is active in n8n
            wf = client.get_workflow(existing_pw["n8n_workflow_id"])
            if wf and wf.get("active", False):
                return dict(existing_pw)

        # Need to provision or reprovision
        internal_cred_id = get_internal_auth_credential_id(db_conn)
        cred_id = conn.get("n8n_credential_id")
        if not cred_id:
            raise ValueError(f"Cannot provision workflow: connection {conn_id} has no n8n_credential_id")

        webhook_path = f"mx-{secrets.token_urlsafe(16)}"
        workflow_name = f"maileo/{capability}/{conn_id}"

        replacements = {
            "__WORKFLOW_NAME__": workflow_name,
            "__WEBHOOK_PATH__": webhook_path,
            "__INTERNAL_AUTH_CRED_ID__": internal_cred_id,
            "__CREDENTIAL_ID__": cred_id,
        }

        if capability == "jira":
            cloud_id = conn.get("settings", {}).get("cloud_id")
            if not cloud_id:
                raise ValueError("Cannot provision Jira executor: missing cloud_id in settings")
            replacements["__BASE_URL__"] = f"https://api.atlassian.com/ex/jira/{cloud_id}"

        rendered_wf = render_template(capability, replacements)

        new_wf_id = None
        try:
            new_wf_id = client.create_workflow(rendered_wf)
            client.activate_workflow(new_wf_id)
        except Exception as e:
            if new_wf_id:
                try:
                    client.delete_workflow(new_wf_id)
                except Exception:
                    pass
            raise N8nError(f"Failed to create/activate workflow for {capability}: {e}")

        # Workflow activated. Upsert row in provisioned_workflows
        old_wf_id = existing_pw["n8n_workflow_id"] if existing_pw else None

        cur.execute("""
            INSERT INTO provisioned_workflows (
                organization_id, connection_id, capability,
                n8n_workflow_id, template_version, webhook_path, status, updated_at
            ) VALUES (
                %s, %s, %s, %s, %s, %s, 'active', now()
            )
            ON CONFLICT (connection_id, capability) DO UPDATE SET
                n8n_workflow_id = EXCLUDED.n8n_workflow_id,
                template_version = EXCLUDED.template_version,
                webhook_path = EXCLUDED.webhook_path,
                status = 'active',
                updated_at = now()
            RETURNING *
        """, (org_id, conn_id, capability, new_wf_id, expected_version, webhook_path))
        saved_pw = cur.fetchone()

        # Log event
        cur.execute("""
            INSERT INTO credential_provisioning_log (
                organization_id, connection_id, capability, event, n8n_workflow_id
            ) VALUES (%s, %s, %s, 'workflow_provisioned', %s)
        """, (org_id, conn_id, capability, new_wf_id))

        if hasattr(db_conn, "commit"):
            db_conn.commit()

        # Deactivate and delete old workflow if different
        if old_wf_id and old_wf_id != new_wf_id:
            try:
                client.deactivate_workflow(old_wf_id)
                client.delete_workflow(old_wf_id)
            except Exception as e:
                logger.warning(f"Could not delete old workflow {old_wf_id}: {e}")

        return dict(saved_pw)

    finally:
        if close_db:
            db_conn.close()
