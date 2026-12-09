"""
Credential Broker Module for Maileo
======================================

This module handles:
1. Secure storage of OAuth tokens (encrypted at rest)
2. Token refresh when expired
3. Provisioning/Updating credentials in n8n via REST API
4. Audit logging of all credential operations

As per Spec 01:
- Uses Python cryptography.Fernet for encryption
- Pattern A: Dynamic credential resolution in n8n workflows
- n8n API: POST /api/v1/credentials (create), PATCH /api/v1/credentials/{id} (update)
"""

import os
import json
import requests
from typing import Optional, Dict, Any, List
from cryptography.fernet import Fernet
import psycopg2
from psycopg2.extras import RealDictCursor
from datetime import datetime, timedelta
import uuid

DATABASE_URL = (os.getenv("DATABASE_URL") or "postgresql://user:password@127.0.0.1:5432/email_intelligence")
N8N_API_KEY = os.getenv("N8N_API_KEY", "")
N8N_API_BASE_URL = (os.getenv("N8N_API_BASE_URL") or "http://localhost:5678/api/v1")
TOKEN_ENCRYPTION_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")

# Initialize Fernet cipher
# The key must be 32 url-safe base64-encoded bytes
# Generate with: Fernet.generate_key()
try:
    if TOKEN_ENCRYPTION_KEY:
        cipher = Fernet(TOKEN_ENCRYPTION_KEY.encode())
    else:
        # Generate a key for development (WARNING: NOT SECURE FOR PRODUCTION)
        cipher = Fernet(Fernet.generate_key())
        print("WARNING: Using auto-generated encryption key. Set TOKEN_ENCRYPTION_KEY in production!")
except Exception as e:
    print(f"Failed to initialize encryption cipher: {e}")
    cipher = None


def encrypt_token(plaintext: str) -> Optional[bytes]:
    """Encrypt a token using Fernet symmetric encryption."""
    if cipher is None:
        raise RuntimeError("Encryption cipher not initialized")
    try:
        return cipher.encrypt(plaintext.encode())
    except Exception as e:
        print(f"Encryption error: {e}")
        return None


def decrypt_token(ciphertext: bytes) -> Optional[str]:
    """Decrypt a token using Fernet symmetric encryption."""
    if cipher is None:
        raise RuntimeError("Encryption cipher not initialized")
    try:
        return cipher.decrypt(ciphertext).decode()
    except Exception as e:
        print(f"Decryption error: {e}")
        return None


class CredentialBroker:
    """
    Main broker class for managing platform credentials.
    """
    
    def __init__(self):
        self.n8n_api_key = N8N_API_KEY
        self.n8n_base_url = N8N_API_BASE_URL
    
    def get_connection(
        self,
        organization_id: str,
        platform: str
    ) -> Optional[Dict[str, Any]]:
        """
        Retrieve a platform connection for an organization.
        Returns None if not found or not active.
        """
        try:
            conn = psycopg2.connect(DATABASE_URL)
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            
            cursor.execute(
                """
                SELECT * FROM platform_connections
                WHERE organization_id = %s AND platform = %s AND status = 'active'
                """,
                (organization_id, platform)
            )
            row = cursor.fetchone()
            
            cursor.close()
            conn.close()
            
            return dict(row) if row else None
        except Exception as e:
            print(f"Error fetching connection: {e}")
            return None
    
    def check_token_expiry(self, connection: Dict[str, Any]) -> bool:
        """
        Check if a token is expired or expiring within safety buffer (2 minutes).
        Returns True if refresh is needed.
        """
        if not connection.get("token_expires_at"):
            return True  # No expiry info, assume needs refresh
        
        expires_at = connection["token_expires_at"]
        if isinstance(expires_at, str):
            expires_at = datetime.fromisoformat(expires_at)
        
        # Refresh if expiring within 2 minutes
        return datetime.utcnow() >= expires_at - timedelta(minutes=2)
    
    def refresh_token(
        self,
        connection: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        """
        Refresh an expired OAuth token.
        
        This is a placeholder - actual refresh logic depends on the platform.
        For Gmail/Google, would call Google's token refresh endpoint.
        For Slack, would call Slack's token refresh endpoint.
        
        Returns updated connection data if successful, None if failed.
        """
        # TODO: Implement platform-specific refresh logic
        # For now, return None to indicate refresh failed
        print(f"Token refresh not yet implemented for platform: {connection['platform']}")
        return None
    
    def provision_n8n_credential(
        self,
        organization_id: str,
        platform: str,
        access_token: str,
        refresh_token: Optional[str] = None
    ) -> Optional[str]:
        """
        Provision or update a credential in n8n for this org+platform.
        Returns the n8n credential ID if successful, None if failed.
        """
        try:
            # Map platform to n8n credential type
            credential_type_map = {
                "gmail": "gmailOAuth2Api",
                "google_calendar": "googleCalendarOAuth2Api",
                "slack": "slackApi",
                "jira": "jiraApi",
                "notion": "notionApi",
                "outlook": "microsoftGraphOAuth2Api",
                "ms_teams": "microsoftTeamsOAuth2Api"
            }
            
            credential_type = credential_type_map.get(platform)
            if not credential_type:
                print(f"Unknown platform: {platform}")
                return None
            
            # Get existing connection to see if we have an n8n credential ID
            connection = self.get_connection(organization_id, platform)
            n8n_credential_id = connection.get("n8n_credential_id") if connection else None
            
            # Build credential data based on platform
            # This is simplified - actual structure depends on n8n credential schema
            credential_data = {
                "accessToken": access_token
            }
            if refresh_token:
                credential_data["refreshToken"] = refresh_token
            
            headers = {
                "X-N8N-API-KEY": self.n8n_api_key,
                "Content-Type": "application/json"
            }
            
            if n8n_credential_id:
                # Update existing credential
                url = f"{self.n8n_base_url}/credentials/{n8n_credential_id}"
                response = requests.patch(url, headers=headers, json={
                    "name": f"{platform}_cred_{organization_id[:8]}",
                    "type": credential_type,
                    "data": credential_data
                })
            else:
                # Create new credential
                url = f"{self.n8n_base_url}/credentials"
                response = requests.post(url, headers=headers, json={
                    "name": f"{platform}_cred_{organization_id[:8]}",
                    "type": credential_type,
                    "data": credential_data
                })
            
            if response.status_code in [200, 201]:
                result = response.json()
                new_credential_id = result.get("id")
                
                # Update database with new credential ID
                self._update_n8n_credential_id(organization_id, platform, new_credential_id)
                
                # Log the provisioning event
                self._log_provisioning(
                    organization_id,
                    platform,
                    "provisioned" if not n8n_credential_id else "refreshed",
                    new_credential_id
                )
                
                return new_credential_id
            else:
                print(f"n8n API error: {response.status_code} - {response.text}")
                self._log_provisioning(
                    organization_id,
                    platform,
                    "provision_failed",
                    None,
                    error_detail=f"n8n API error: {response.status_code}"
                )
                return None
                
        except Exception as e:
            print(f"Error provisioning n8n credential: {e}")
            self._log_provisioning(
                organization_id,
                platform,
                "provision_failed",
                None,
                error_detail=str(e)
            )
            return None
    
    def _update_n8n_credential_id(
        self,
        organization_id: str,
        platform: str,
        n8n_credential_id: str
    ) -> bool:
        """Update the n8n_credential_id in the database."""
        try:
            conn = psycopg2.connect(DATABASE_URL)
            cursor = conn.cursor()
            
            cursor.execute(
                """
                UPDATE platform_connections
                SET n8n_credential_id = %s, updated_at = NOW()
                WHERE organization_id = %s AND platform = %s
                """,
                (n8n_credential_id, organization_id, platform)
            )
            
            conn.commit()
            cursor.close()
            conn.close()
            return True
        except Exception as e:
            print(f"Error updating n8n credential ID: {e}")
            return False
    
    def _log_provisioning(
        self,
        organization_id: str,
        platform: str,
        action: str,
        n8n_credential_id: Optional[str],
        error_detail: Optional[str] = None
    ) -> bool:
        """Log a credential provisioning event to the audit trail."""
        try:
            conn = psycopg2.connect(DATABASE_URL)
            cursor = conn.cursor()
            
            # Get the platform_connection_id
            cursor.execute(
                """
                SELECT id FROM platform_connections
                WHERE organization_id = %s AND platform = %s
                """,
                (organization_id, platform)
            )
            result = cursor.fetchone()
            connection_id = result[0] if result else None
            
            cursor.execute(
                """
                INSERT INTO credential_provisioning_log
                (platform_connection_id, action, n8n_credential_id, error_detail)
                VALUES (%s, %s, %s, %s)
                """,
                (connection_id, action, n8n_credential_id, error_detail)
            )
            
            conn.commit()
            cursor.close()
            conn.close()
            return True
        except Exception as e:
            print(f"Error logging provisioning event: {e}")
            return False
    
    def get_credential_for_action(
        self,
        organization_id: str,
        platform: str,
        request_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Main entry point: Get a ready-to-use credential for executing an action.
        
        Process:
        1. Look up the connection
        2. Check if it exists and is active
        3. Check if token needs refresh
        4. Refresh if needed
        5. Provision/update in n8n
        6. Return the n8n_credential_id
        
        Returns dict with n8n_credential_id, or None if failed.
        """
        # Step 1: Get connection
        connection = self.get_connection(organization_id, platform)
        if not connection:
            print(f"No active connection found for org {organization_id}, platform {platform}")
            return None
        
        # Step 2: Check token expiry
        needs_refresh = self.check_token_expiry(connection)
        
        if needs_refresh:
            # Step 3: Refresh token
            refreshed = self.refresh_token(connection)
            if not refreshed:
                # Mark connection as error
                self._mark_connection_error(organization_id, platform)
                return None
            
            # Update connection with new tokens
            self._update_tokens(organization_id, platform, refreshed)
            connection = refreshed
        
        # Step 4: Provision/update in n8n
        access_token = decrypt_token(connection["encrypted_access_token"])
        refresh_token = decrypt_token(connection["encrypted_refresh_token"]) if connection.get("encrypted_refresh_token") else None
        
        if not access_token:
            print("Failed to decrypt access token")
            return None
        
        n8n_credential_id = self.provision_n8n_credential(
            organization_id,
            platform,
            access_token,
            refresh_token
        )
        
        if n8n_credential_id:
            return {
                "n8n_credential_id": n8n_credential_id,
                "platform": platform,
                "organization_id": organization_id
            }
        else:
            return None
    
    def _mark_connection_error(self, organization_id: str, platform: str) -> bool:
        """Mark a connection as having an error (e.g., refresh failed)."""
        try:
            conn = psycopg2.connect(DATABASE_URL)
            cursor = conn.cursor()
            
            cursor.execute(
                """
                UPDATE platform_connections
                SET status = 'error', updated_at = NOW()
                WHERE organization_id = %s AND platform = %s
                """,
                (organization_id, platform)
            )
            
            conn.commit()
            cursor.close()
            conn.close()
            return True
        except Exception as e:
            print(f"Error marking connection error: {e}")
            return False
    
    def _update_tokens(
        self,
        organization_id: str,
        platform: str,
        updated_data: Dict[str, Any]
    ) -> bool:
        """Update encrypted tokens in the database after refresh."""
        try:
            conn = psycopg2.connect(DATABASE_URL)
            cursor = conn.cursor()
            
            encrypted_access = encrypt_token(updated_data["access_token"])
            encrypted_refresh = encrypt_token(updated_data["refresh_token"]) if updated_data.get("refresh_token") else None
            expires_at = updated_data.get("expires_at")
            
            cursor.execute(
                """
                UPDATE platform_connections
                SET encrypted_access_token = %s,
                    encrypted_refresh_token = %s,
                    token_expires_at = %s,
                    last_refreshed_at = NOW(),
                    updated_at = NOW()
                WHERE organization_id = %s AND platform = %s
                """,
                (encrypted_access, encrypted_refresh, expires_at, organization_id, platform)
            )
            
            conn.commit()
            cursor.close()
            conn.close()
            return True
        except Exception as e:
            print(f"Error updating tokens: {e}")
            return False


# Singleton instance
broker = CredentialBroker()
