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


# --------------------------------------------------------------------------
# Contact e-mail
# --------------------------------------------------------------------------
# NCBI's E-utilities policy requires a real contact address on every request so
# they can reach the operator before blocking them. GeneTool used to send a
# placeholder, which meant every install shared one identity: one user's heavy
# run got everybody throttled, and NCBI had no way to warn anyone. There is no
# default any more -- the address belongs to whoever is running the program.

EMAIL_USERNAME = "ncbi_contact_email"

_SESSION_EMAIL_CACHE: Optional[str] = None


# Older builds pre-filled this placeholder and could save it as though the
# user had typed it. It reaches nobody, so it is treated as "not set".
_RETIRED_PLACEHOLDERS = frozenset({"genetool@desktop.local"})


def _usable(email: Optional[str]) -> Optional[str]:
    if not email:
        return None
    email = email.strip()
    if email.lower() in _RETIRED_PLACEHOLDERS or email.lower().endswith(".local"):
        return None
    return email


def get_ncbi_email() -> Optional[str]:
    """Returns the user's own NCBI contact address, or None if unset."""
    global _SESSION_EMAIL_CACHE
    if _usable(_SESSION_EMAIL_CACHE):
        return _SESSION_EMAIL_CACHE

    try:
        import keyring
        return _usable(keyring.get_password(SERVICE_NAME, EMAIL_USERNAME))
    except Exception as e:
        logger.debug("Keyring read error (email): %s", e)
        return None


def set_ncbi_email(email: Optional[str]) -> bool:
    """Stores the user's NCBI contact address alongside the API key."""
    global _SESSION_EMAIL_CACHE
    _SESSION_EMAIL_CACHE = email

    try:
        import keyring
        if email:
            keyring.set_password(SERVICE_NAME, EMAIL_USERNAME, email)
        else:
            try:
                keyring.delete_password(SERVICE_NAME, EMAIL_USERNAME)
            except Exception as e:
                logger.debug("Keyring delete_password skipped (email): %s", e)
        return True
    except Exception as e:
        logger.debug("Keyring store error (email): %s", e)
        return False


_EMAIL_SHAPE = None


def looks_like_email(text: Optional[str]) -> bool:
    """A plain shape check: something@domain.tld, no spaces."""
    import re
    global _EMAIL_SHAPE
    if _EMAIL_SHAPE is None:
        _EMAIL_SHAPE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    return bool(text) and bool(_EMAIL_SHAPE.match(text.strip()))


def has_ncbi_contact() -> bool:
    """True when the user has supplied the address NCBI requires."""
    email = get_ncbi_email()
    return bool(email and "@" in email)
