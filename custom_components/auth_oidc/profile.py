"""Authenticated, self-only access information and a native HA sidebar panel."""

from pathlib import Path
from typing import TYPE_CHECKING

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback

from .rbac import KEY, groups_for_user, groups_known
from .rbac.metadata import user_details

if TYPE_CHECKING:
    import probatio as vol
else:
    import voluptuous as vol


def membership_info(hass, user):
    """Describe whether memberships came from this runtime or durable storage."""
    metadata = list(user_details(hass, user))
    source = (
        "scim"
        if any(item.get("groups_source") == "scim" for item in metadata)
        else "live"
        if any(item.get("groups_source") == "live" for item in metadata)
        else "persisted"
        if any(item.get("groups_source") == "persisted" for item in metadata)
        else "none"
    )
    verified_at = max(
        (
            value
            for item in metadata
            if isinstance(value := item.get("verified_at"), str)
        ),
        default=None,
    )
    return {"oidc_groups_source": source, "oidc_verified_at": verified_at}


@callback
@websocket_api.websocket_command(
    {
        "type": "auth_oidc/profile",
        vol.Optional("include_dashboards", default=True): bool,
    }
)
def websocket_profile(hass, connection, message):
    """Return only the authenticated user's groups, roles and access decisions."""
    user = connection.user
    groups = groups_for_user(hass, user)
    has_oidc = any(
        credential.auth_provider_type == "auth_oidc" for credential in user.credentials
    )
    status = (
        "not_linked"
        if not has_oidc
        else "known"
        if groups_known(hass, user)
        else "login_required"
    )
    policy = hass.data.get(KEY)
    roles = []
    if policy is not None:
        for name in sorted(policy.assigned_roles(user)):
            if name not in policy.roles:
                continue
            roles.append(
                {
                    "name": name,
                    "scope": policy.scopes.get(name, "dashboard_only"),
                    "direct": name in policy.users.get(user.id, []),
                    "matching_groups": sorted(
                        groups.intersection(policy.oidc_groups.get(name, []))
                    ),
                }
            )
    dashboards = []
    if message.get("include_dashboards", True):
        overrides = hass.data.get(frontend.DATA_PANELS_CONFIG, {})
        for path, panel in hass.data.get(frontend.DATA_PANELS, {}).items():
            if panel.component_name != "lovelace" or (
                policy is not None and not policy.allows(user, path)
            ):
                continue
            settings = overrides.get(path, {})
            dashboards.append(
                {
                    "path": path,
                    "title": settings.get("title") or panel.sidebar_title or path,
                    "admin_only": settings.get("require_admin", panel.require_admin),
                    "show_in_sidebar": settings.get(
                        "show_in_sidebar", panel.show_in_sidebar
                    ),
                }
            )
    connection.send_result(
        message["id"],
        {
            "user": {
                "id": user.id,
                "name": user.name,
                "is_owner": user.is_owner,
                "is_admin": user.is_admin,
            },
            "ha_groups": sorted(group.id for group in user.groups),
            "oidc_groups": sorted(groups),
            "oidc_status": status,
            **membership_info(hass, user),
            "rbac_enabled": policy is not None and policy.enabled,
            "roles": roles,
            "dashboards": sorted(dashboards, key=lambda item: item["title"]),
        },
    )


async def async_setup_profile(hass):
    """Register a non-admin panel and a WebSocket command without user selectors."""
    if hass.data.get("auth_oidc_profile_registered"):
        return
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/static/auth_oidc/profile.js",
                str(Path(__file__).parent / "static/profile.js"),
                True,
            )
        ]
    )
    websocket_api.async_register_command(hass, websocket_profile)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path="oidc-my-access",
        webcomponent_name="auth-oidc-profile",
        sidebar_title="My access",
        sidebar_icon="mdi:account-key-outline",
        module_url="/static/auth_oidc/profile.js?v=0.5.0-profile2",
        require_admin=False,
    )
    hass.data["auth_oidc_profile_registered"] = True
