"""UI setup and extensible role management."""

from copy import deepcopy
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import probatio as vol
else:
    import voluptuous as vol
from homeassistant import config_entries
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.helpers import selector


def group_selector():
    """Select multiple exact OIDC group names."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[],
            multiple=True,
            custom_value=True,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def oidc_available(hass):
    """Check whether the configured authentication provider supports groups."""
    return any(
        provider.type == "auth_oidc"
        for provider in getattr(hass.auth, "auth_providers", [])
    )


DOMAIN = "dashboard_rbac"


class DashboardRBACOptionsFlow(config_entries.OptionsFlow):
    """Manage an extensible set of roles and assignments."""

    def __init__(self, entry):
        self._settings = deepcopy(dict(entry.options or entry.data))
        self._selected_role = None
        self._settings.setdefault("oidc_groups", {})
        self._settings.setdefault("scopes", {})

    async def async_step_init(self, user_input=None):
        """Show the role management menu."""
        del user_input
        options = ["access_control", "add_role"]
        if self._settings["roles"]:
            options.extend(["edit_role", "delete_role"])
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_access_control(self, user_input=None):
        """Enable or disable dashboard enforcement."""
        if user_input is not None:
            self._settings["enabled"] = user_input["enabled"]
            return self.async_create_entry(title="", data=self._settings)
        return self.async_show_form(
            step_id="access_control",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "enabled", default=self._settings.get("enabled", False)
                    ): bool,
                }
            ),
        )

    async def async_step_add_role(self, user_input=None):
        """Create a new role."""
        self._selected_role = None
        return await self.async_step_role(user_input)

    async def async_step_edit_role(self, user_input=None):
        """Select a role to edit."""
        if user_input is not None:
            self._selected_role = user_input["role"]
            return await self.async_step_role()
        return self._choose_role("edit_role")

    async def async_step_delete_role(self, user_input=None):
        """Delete a role and all of its assignments."""
        if user_input is not None:
            role = user_input["role"]
            self._settings["roles"].pop(role)
            self._settings["oidc_groups"].pop(role, None)
            self._settings["scopes"].pop(role, None)
            for roles in self._settings["users"].values():
                if role in roles:
                    roles.remove(role)
            return self.async_create_entry(title="", data=self._settings)
        return self._choose_role("delete_role")

    def _choose_role(self, step):
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema(
                {
                    vol.Required("role"): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=sorted(self._settings["roles"]),
                            mode=selector.SelectSelectorMode.DROPDOWN,
                        )
                    ),
                }
            ),
        )

    # The form preserves references for both users and dashboards.
    # pylint: disable-next=too-many-locals,too-many-branches
    async def async_step_role(self, user_input=None):
        """Edit dashboards, users and groups for one role."""
        errors = {}
        roles = self._settings["roles"]
        users = self._settings["users"]
        if user_input is not None:
            name = user_input["name"].strip()
            if not name:
                errors["name"] = "empty_name"
            elif name != self._selected_role and name in roles:
                errors["name"] = "duplicate_role"
            else:
                group_mappings = self._settings["oidc_groups"]
                # Preserve mappings when OIDC is absent and its field is hidden.
                group_names = user_input.get(
                    "oidc_groups", group_mappings.get(self._selected_role, [])
                )
                if self._selected_role:
                    roles.pop(self._selected_role)
                    group_mappings.pop(self._selected_role, None)
                group_mappings[name] = list(dict.fromkeys(group_names))
                scope = user_input.get(
                    "scope",
                    self._settings["scopes"].get(self._selected_role, "dashboard_only"),
                )
                if self._selected_role:
                    self._settings["scopes"].pop(self._selected_role, None)
                self._settings["scopes"][name] = scope
                for assigned in users.values():
                    if self._selected_role in assigned:
                        assigned.remove(self._selected_role)
                roles[name] = user_input.get("dashboards", [])
                for user_id in user_input.get("users", []):
                    assigned = users.setdefault(user_id, [])
                    if name not in assigned:
                        assigned.append(name)
                return self.async_create_entry(title="", data=self._settings)

        panels = self.hass.data.get(DATA_PANELS, {})
        dashboard_options = {"lovelace": "Overview (lovelace)"}
        for path, panel in panels.items():
            if panel.component_name == "lovelace":
                dashboard_options[path] = f"{panel.sidebar_title or path} ({path})"
        # Preserve assignments to dashboards/users temporarily missing from HA.
        for paths in roles.values():
            for path in paths:
                dashboard_options.setdefault(path, path)
        dashboard_options["*"] = "All dashboards (including future dashboards)"
        user_options = {
            u.id: f"{u.name or 'Unnamed user'} ({u.id})"
            for u in await self.hass.auth.async_get_users()
        }
        for user_id in users:
            user_options.setdefault(user_id, f"Unavailable user ({user_id})")
        defaults = user_input or {
            "name": self._selected_role or "",
            "scope": self._settings["scopes"].get(
                self._selected_role, "dashboard_only"
            ),
            "oidc_groups": self._settings["oidc_groups"].get(self._selected_role, []),
            "dashboards": roles.get(self._selected_role, []),
            "users": [
                uid
                for uid, assigned in users.items()
                if self._selected_role in assigned
            ],
        }

        def multi(options):
            return selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {"value": key, "label": label} for key, label in options.items()
                    ],
                    multiple=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            )

        schema = {
            vol.Required("name", default=defaults.get("name", "")): str,
            vol.Required(
                "scope", default=defaults.get("scope", "dashboard_only")
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {
                            "value": "dashboard_only",
                            "label": "Dashboard only (assigned dashboards in sidebar)",
                        },
                        {
                            "value": "read_only",
                            "label": "Read only (view states; no control)",
                        },
                        {"value": "user", "label": "User (view and control)"},
                        {
                            "value": "admin",
                            "label": "Administrator (full Home Assistant access)",
                        },
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional("dashboards", default=defaults.get("dashboards", [])): multi(
                dashboard_options
            ),
            vol.Optional("users", default=defaults.get("users", [])): multi(
                user_options
            ),
        }
        if oidc_available(self.hass):
            schema[
                vol.Optional("oidc_groups", default=defaults.get("oidc_groups", []))
            ] = group_selector()
        return self.async_show_form(
            step_id="role", errors=errors, data_schema=vol.Schema(schema)
        )
