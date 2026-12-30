"""Provider catalog and helpers for OIDC providers."""

from __future__ import annotations

from typing import Any

from .const import OIDC_PROVIDERS, REPO_ROOT_URL


def get_provider_config(key: str) -> dict[str, Any]:
    """Return provider configuration by key."""
    return OIDC_PROVIDERS.get(key, {})


def get_provider_name(key: str | None) -> str:
    """Return provider display name by key."""
    if not key:
        return "Unknown Provider"
    return OIDC_PROVIDERS.get(key, {}).get("name", "Unknown Provider")


def get_provider_docs_url(key: str | None) -> str:
    """Return documentation URL for a provider key."""
    page = "keycloak" if key == "keycloak" else "oidc-setup"
    return f"{REPO_ROOT_URL}/docs/{page}/"
