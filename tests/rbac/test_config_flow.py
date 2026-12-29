"""Exercise role lifecycle with lightweight HA UI test doubles."""

import importlib.util
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import patch


class Flow:
    def __init_subclass__(cls, **kwargs):
        pass

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_show_menu(self, **kwargs):
        return {"type": "menu", **kwargs}


class Select:
    def __init__(self, config):
        self.config = config

    def __call__(self, value):
        return value


def load_flow():
    modules = {
        name: ModuleType(name)
        for name in (
            "homeassistant",
            "homeassistant.config_entries",
            "homeassistant.components",
            "homeassistant.components.frontend",
            "homeassistant.core",
            "homeassistant.helpers",
            "homeassistant.helpers.selector",
        )
    }
    entries = modules["homeassistant.config_entries"]
    entries.ConfigFlow = entries.OptionsFlow = Flow
    modules["homeassistant"].config_entries = entries
    modules["homeassistant.components.frontend"].DATA_PANELS = "panels"
    modules["homeassistant.core"].callback = lambda fn: fn
    selector = modules["homeassistant.helpers.selector"]
    selector.SelectSelector = Select
    selector.SelectSelectorConfig = lambda **kwargs: kwargs
    selector.SelectSelectorMode = SimpleNamespace(DROPDOWN="dropdown")
    modules["homeassistant.helpers"].selector = selector
    spec = importlib.util.spec_from_file_location(
        "rbac_flow",
        Path(__file__).parents[2] / "custom_components/auth_oidc/rbac/options.py",
    )
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", modules):
        spec.loader.exec_module(module)
    return module


module = load_flow()


class RoleFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.settings = {
            "roles": {"family": ["lovelace"], "guest": ["guest"]},
            "users": {"alice": ["family", "guest"], "bob": ["guest"]},
            "oidc_groups": {"guest": ["visitors"]},
            "scopes": {},
        }
        self.flow = module.DashboardRBACOptionsFlow(
            SimpleNamespace(options=self.settings, data={})
        )

        async def get_users():
            return [SimpleNamespace(id="alice", name="Alice")]

        self.flow.hass = SimpleNamespace(
            data={"panels": {}}, auth=SimpleNamespace(async_get_users=get_users)
        )

    async def test_add_role_does_not_change_existing_assignments(self):
        result = await self.flow.async_step_add_role(
            {"name": "child", "dashboards": ["kids"], "users": ["alice"]}
        )
        self.assertEqual(result["data"]["users"]["alice"], ["family", "guest", "child"])
        self.assertEqual(result["data"]["users"]["bob"], ["guest"])
        self.assertNotIn("child", self.settings["roles"])

    async def test_rename_preserves_other_roles_and_updates_assignments(self):
        await self.flow.async_step_edit_role({"role": "guest"})
        result = await self.flow.async_step_role(
            {"name": "visitor", "dashboards": ["new"], "users": ["bob"]}
        )
        self.assertNotIn("guest", result["data"]["roles"])
        self.assertEqual(result["data"]["oidc_groups"], {"visitor": ["visitors"]})
        self.assertEqual(
            result["data"]["users"], {"alice": ["family"], "bob": ["visitor"]}
        )

    async def test_delete_only_removes_selected_role(self):
        result = await self.flow.async_step_delete_role({"role": "guest"})
        self.assertEqual(result["data"]["users"], {"alice": ["family"], "bob": []})
        self.assertEqual(result["data"]["roles"], {"family": ["lovelace"]})
        self.assertEqual(result["data"]["oidc_groups"], {})

    async def test_duplicate_and_empty_name_are_rejected(self):
        for name, error in [("family", "duplicate_role"), ("  ", "empty_name")]:
            result = await self.flow.async_step_add_role(
                {"name": name, "dashboards": [], "users": []}
            )
            self.assertEqual(result["errors"], {"name": error})
        self.assertEqual(self.flow._settings, self.settings)

    async def test_missing_users_and_dashboards_remain_selectable(self):
        result = await self.flow.async_step_edit_role({"role": "guest"})
        schema = result["data_schema"].schema
        selectors = {str(key): value for key, value in schema.items()}
        self.assertIn(
            "bob", [item["value"] for item in selectors["users"].config["options"]]
        )
        self.assertIn(
            "guest",
            [item["value"] for item in selectors["dashboards"].config["options"]],
        )

    async def test_empty_instance_offers_add_role_only(self):
        flow = module.DashboardRBACOptionsFlow(
            SimpleNamespace(options={}, data={"roles": {}, "users": {}})
        )
        result = await flow.async_step_init()
        self.assertEqual(result["menu_options"], ["access_control", "add_role"])

    async def test_group_field_only_with_active_oidc_provider(self):
        result = await self.flow.async_step_edit_role({"role": "guest"})
        self.assertNotIn(
            "oidc_groups", [str(key) for key in result["data_schema"].schema]
        )
        self.flow.hass.auth.auth_providers = [SimpleNamespace(type="auth_oidc")]
        result = await self.flow.async_step_role()
        self.assertIn("oidc_groups", [str(key) for key in result["data_schema"].schema])
        result = await self.flow.async_step_role(
            {
                "name": "guest",
                "dashboards": ["guest"],
                "users": [],
                "oidc_groups": ["new-group"],
            }
        )
        self.assertEqual(result["data"]["oidc_groups"]["guest"], ["new-group"])
