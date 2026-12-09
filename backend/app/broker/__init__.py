"""
Broker package for Maileo (Spec 02)
"""
from app.broker.encryption import encrypt_token, decrypt_token
from app.broker.locks import connection_lock, BrokerBusy
from app.broker.state_store import save_oauth_state, pop_oauth_state
from app.broker.token_broker import (
    get_valid_access_token,
    ensure_n8n_credential_synced,
    provision_connection,
    mark_needs_reconnect,
    log_provisioning_event,
    load_connection,
    CredentialNotUsable,
    CredentialRefreshFailed,
    TransientProviderError,
)

__all__ = [
    "encrypt_token",
    "decrypt_token",
    "connection_lock",
    "BrokerBusy",
    "save_oauth_state",
    "pop_oauth_state",
    "get_valid_access_token",
    "ensure_n8n_credential_synced",
    "provision_connection",
    "mark_needs_reconnect",
    "log_provisioning_event",
    "load_connection",
    "CredentialNotUsable",
    "CredentialRefreshFailed",
    "TransientProviderError",
]
