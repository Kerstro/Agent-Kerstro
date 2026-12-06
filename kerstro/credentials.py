"""Provider API-key access with Windows Credential Manager and .env fallback."""

from __future__ import annotations

import os


def read_api_key(name: str) -> str:
    """Read a saved Windows credential, falling back to an existing environment key."""
    try:
        import win32cred
        import pywintypes
    except ImportError:
        return os.environ.get(name, "").strip()

    target = f"Kerstro/{name}"
    try:
        credential = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as exc:
        if getattr(exc, "winerror", None) != 1168:
            raise RuntimeError(
                f"Could not read {name} from Windows Credential Manager."
            ) from exc
        return os.environ.get(name, "").strip()

    secret = credential.get("CredentialBlob", b"")
    if isinstance(secret, bytes):
        secret = secret.decode("utf-16-le")
    return str(secret).strip() or os.environ.get(name, "").strip()


def store_api_key(name: str, secret: str) -> None:
    """Persist an API key in the current Windows user's Credential Manager."""
    try:
        import win32cred
        import pywintypes
    except ImportError as exc:
        raise RuntimeError(
            "Windows Credential Manager support is unavailable; install the "
            "project requirements before saving an API key."
        ) from exc

    try:
        win32cred.CredWrite(
            {
                "Type": win32cred.CRED_TYPE_GENERIC,
                "TargetName": f"Kerstro/{name}",
                "CredentialBlob": secret,
                "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                "UserName": "Kerstro",
            },
            0,
        )
    except pywintypes.error as exc:
        raise RuntimeError(
            f"Could not save {name} in Windows Credential Manager."
        ) from exc
