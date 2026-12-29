"""Resolve metadata through the user's exact OIDC provider credentials."""


def user_details(hass, user):
    """Yield current metadata for credentials owned by the active provider."""
    for provider in hass.auth.auth_providers:
        if provider.type != "auth_oidc":
            continue
        for credential in user.credentials:
            if (
                credential.auth_provider_type == provider.type
                and credential.auth_provider_id == provider.id
            ):
                yield provider.dashboard_user_details(credential.data.get("sub"))
