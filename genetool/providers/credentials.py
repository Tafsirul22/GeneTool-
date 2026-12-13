"""Secure credential management using Windows Credential Manager via keyring."""

from __future__ import annotations
import logging
from typing import Optional

logger = logging.getLogger(__name__)

SERVICE_NAME = "GeneTool_NCBI"
USERNAME = "ncbi_api_key"

# In-memory session cache for test mock or when keyring fails
_SESSION_KEY_CACHE: Optional[str] = None


def get_ncbi_api_key() -> Optional[str]:
    """Retrieves NCBI API key securely from Windows Credential Manager or session cache."""
    global _SESSION_KEY_CACHE
    if _SESSION_KEY_CACHE:
        return _SESSION_KEY_CACHE

    try:
        import keyring
        key = keyring.get_password(SERVICE_NAME, USERNAME)
        return key
    except Exception as e:
        logger.debug(f"Keyring read error: {e}")
        return None


def set_ncbi_api_key(api_key: Optional[str]) -> bool:
    """Stores NCBI API key in Windows Credential Manager. Never written to disk or logs."""
    global _SESSION_KEY_CACHE
    _SESSION_KEY_CACHE = api_key

    try:
        import keyring
        if api_key:
            keyring.set_password(SERVICE_NAME, USERNAME, api_key)
        else:
            try:
                keyring.delete_password(SERVICE_NAME, USERNAME)
            except Exception as e:
                # Harmless if no stored password existed to delete
                logger.debug("Keyring delete_password skipped: %s", e)
        return True
    except Exception as e:
        logger.debug(f"Keyring store error: {e}")
        # Retain in memory session
        return False
