"""Resolve metadata through the user's exact OIDC provider credentials."""


def user_details(hass, user):
    """Yield current metadata for credentials owned by the active provider."""
    scim = hass.data.get("auth_oidc_scim")
    if scim is not None and scim.managed(user.id):
        yield {
            "groups": scim.groups_for_user(user.id),
            "groups_source": "scim",
            "verified_at": scim.data["users"][user.id]["modified"],
        }
        return
    active = [
        provider
        for provider in hass.auth.auth_providers
        if provider.type == "auth_oidc"
    ]
    if not active:
        cache = hass.data.get("auth_oidc_startup_memberships")
        if cache is not None:
            for credential in user.credentials:
                if (
                    credential.auth_provider_type == "auth_oidc"
                    and credential.auth_provider_id == "default"
                ):
                    snapshot = cache.get(credential.data.get("sub"))
                    yield (
                        {**snapshot, "groups_source": "persisted"}
                        if "groups" in snapshot
                        else {}
                    )
        return
    for provider in active:
        if provider.type != "auth_oidc":
            continue
        for credential in user.credentials:
            if (
                credential.auth_provider_type == provider.type
                and credential.auth_provider_id == provider.id
            ):
                yield provider.dashboard_user_details(credential.data.get("sub"))
