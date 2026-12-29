"""Integrated dashboard authorization using validated OIDC login metadata."""

import logging

from homeassistant.const import EVENT_PANELS_UPDATED
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryError

from .policy import Policy, wrap_handler

KEY = "auth_oidc_dashboard_rbac"
COMMANDS = (
    "get_panels",
    "lovelace/dashboards/list",
    "lovelace/config",
    "lovelace/config/save",
    "lovelace/config/delete",
)
_LOGGER = logging.getLogger(__name__)


def groups_for_user(hass, user):
    """Read only metadata associated with this user's provider credentials."""
    groups = set()
    for provider in hass.auth.auth_providers:
        if provider.type != "auth_oidc":
            continue
        for credential in user.credentials:
            if (
                credential.auth_provider_type == provider.type
                and credential.auth_provider_id == provider.id
            ):
                details = provider.dashboard_user_details(credential.data.get("sub"))
                groups.update(details.get("groups", []))
    return groups


async def async_setup_rbac(hass, entry):
    """Install guards and migrate disabled legacy RBAC settings once."""
    if "dashboard_rbac" in hass.data:
        raise ConfigEntryError(
            "Remove the standalone Dashboard RBAC integration and restart HA first"
        )
    if "rbac" not in entry.options:
        settings = {"enabled": False, "roles": {}, "users": {}, "oidc_groups": {}}
        legacy = hass.config_entries.async_entries("dashboard_rbac")
        if legacy:
            settings.update(dict(legacy[0].options or legacy[0].data))
            settings["enabled"] = True
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "rbac": settings}
        )
    registry = hass.data.get("websocket_api", {})
    if any(
        command not in registry
        or not isinstance(registry[command], tuple)
        or len(registry[command]) != 2
        for command in COMMANDS
    ):
        raise ConfigEntryError(
            "Unsupported HA WebSocket registry; dashboard guards cannot be installed"
        )
    policy = Policy(
        dict(entry.options["rbac"]), lambda user: groups_for_user(hass, user)
    )
    originals = {command: registry[command] for command in COMMANDS}
    for command, (handler, schema) in originals.items():
        registry[command] = (callback(wrap_handler(command, handler, policy)), schema)
    hass.data[KEY] = policy
    entry.async_on_unload(entry.add_update_listener(async_update_options))
    hass.bus.async_fire(EVENT_PANELS_UPDATED)
    _LOGGER.warning(
        "Dashboard RBAC uses internal HA APIs; entity and service permissions are unaffected"
    )


async def async_update_options(hass, entry):
    """Refresh policy without rebuilding authentication or interrupting sessions."""
    policy = hass.data[KEY]
    settings = dict(entry.options.get("rbac", {}))
    policy.enabled = settings.get("enabled", False)
    policy.roles = settings.get("roles", {})
    policy.users = settings.get("users", {})
    policy.oidc_groups = settings.get("oidc_groups", {})
    hass.bus.async_fire(EVENT_PANELS_UPDATED)
