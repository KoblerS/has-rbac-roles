import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location(
    "policy", Path(__file__).parents[2] / "custom_components/auth_oidc/rbac/policy.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Connection:
    def __init__(self, admin=False):
        self.user = SimpleNamespace(id="child", is_admin=admin)
        self.responses = []

    def send_result(self, *args):
        self.responses.append(args)

    def send_message(self, message):
        self.responses.append(message)

    def send_error(self, *args):
        self.responses.append(args)


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.policy = module.Policy(
            {
                "roles": {"child": ["dashboard-child"], "overview": ["lovelace"]},
                "users": {"child": ["child"]},
            }
        )
        self.connection = Connection()

    def test_denied_config_never_reaches_backend(self):
        def original(*args):
            self.fail("Forbidden config reached HA")

        for command in (
            "lovelace/config",
            "lovelace/config/save",
            "lovelace/config/delete",
        ):
            handler = module.wrap_handler(command, original, self.policy)
            for path in (None, "dashboard-secret", "dashboard-child/secret"):
                handler(None, self.connection, {"id": 1, "url_path": path})
                self.assertEqual(self.connection.responses[-1][1], "unauthorized")

    def test_allowed_config_delegates(self):
        calls = []
        handler = module.wrap_handler(
            "lovelace/config", lambda *args: calls.append(args), self.policy
        )
        handler(None, self.connection, {"id": 1, "url_path": "dashboard-child"})
        self.assertEqual(len(calls), 1)

    def test_existing_handler_enforces_live_role_changes(self):
        calls = []
        handler = module.wrap_handler(
            "lovelace/config", lambda *args: calls.append(args), self.policy
        )
        message = {"id": 1, "url_path": "dashboard-child"}
        handler(None, self.connection, message)
        self.policy.roles = {"child": []}
        handler(None, self.connection, message)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.connection.responses[-1][1], "unauthorized")
        self.policy.roles = {"child": ["dashboard-child"]}
        self.policy.users = {}
        handler(None, self.connection, message)
        self.assertEqual(len(calls), 1)

    def test_panels_filters_message_for_dashboard_only(self):
        panels = {
            "dashboard-child": {"component_name": "lovelace"},
            "dashboard-secret": {"component_name": "lovelace"},
            "config": {"component_name": "config"},
        }

        def original(hass, connection, message):
            connection.send_message(
                {"id": 1, "type": "result", "success": True, "result": panels}
            )

        module.wrap_handler("get_panels", original, self.policy)(
            None, self.connection, {"id": 1}
        )
        self.assertEqual(
            set(self.connection.responses[0]["result"]) - {"home", "lovelace"},
            {"dashboard-child"},
        )
        self.assertIn("dashboard-secret", panels)

    def test_dashboard_only_hides_system_panels_but_keeps_profile(self):
        panels = {
            name: {"component_name": name}
            for name in ["energy", "activity", "history", "media-browser", "config"]
        }
        panels["oidc-my-access"] = {"component_name": "custom"}
        panels["dashboard-child"] = {"component_name": "lovelace"}
        panels["secret"] = {"component_name": "lovelace"}

        def original(hass, connection, message):
            connection.send_result(1, panels)

        handler = module.wrap_handler("get_panels", original, self.policy)
        handler(None, self.connection, {"id": 1})
        self.assertEqual(
            set(self.connection.responses[-1][1]) - {"home", "lovelace"},
            {"dashboard-child", "oidc-my-access"},
        )
        self.policy.scopes = {"child": "user"}
        handler(None, self.connection, {"id": 1})
        self.assertIn("energy", self.connection.responses[-1][1])
        self.assertNotIn("secret", self.connection.responses[-1][1])
        self.policy.scopes = {"child": "read_only"}
        handler(None, self.connection, {"id": 1})
        self.assertIn("history", self.connection.responses[-1][1])
        self.connection.user.is_admin = True
        self.policy.scopes = {"child": "dashboard_only"}
        handler(None, self.connection, {"id": 1})
        self.assertNotIn("energy", self.connection.responses[-1][1])
        self.policy.scopes = {"child": "admin"}
        handler(None, self.connection, {"id": 1})
        self.assertEqual(
            set(self.connection.responses[-1][1]) - {"home", "lovelace"}, set(panels)
        )

    def test_native_profile_is_available_without_dashboard_permissions(self):
        self.policy.users = {}
        panels = {
            "profile": {"component_name": "profile", "url_path": "profile"},
            "notfound": {"component_name": "notfound", "url_path": "notfound"},
            "oidc-my-access": {
                "component_name": "custom",
                "url_path": "oidc-my-access",
            },
            "energy": {"component_name": "energy", "url_path": "energy"},
            "history": {"component_name": "history", "url_path": "history"},
            "media-browser": {
                "component_name": "media-browser",
                "url_path": "media-browser",
            },
        }
        filtered = self.policy.filter_panels(self.connection.user, panels)
        self.assertEqual(filtered["profile"], panels["profile"])
        self.assertEqual(filtered["notfound"], panels["notfound"])
        self.assertNotIn("energy", filtered)
        self.assertNotIn("history", filtered)
        self.assertNotIn("media-browser", filtered)

    def test_default_route_falls_back_to_allowed_dashboard_or_access_profile(self):
        panels = {
            "home": {"component_name": "home", "url_path": "home"},
            "lovelace": {"component_name": "lovelace", "url_path": "lovelace"},
            "dashboard-child": {
                "component_name": "lovelace",
                "url_path": "dashboard-child",
            },
            "oidc-my-access": {
                "component_name": "custom",
                "url_path": "oidc-my-access",
            },
        }
        filtered = self.policy.filter_panels(self.connection.user, panels)
        for key in ("home", "lovelace"):
            self.assertEqual(filtered[key]["url_path"], "dashboard-child")
            self.assertFalse(filtered[key]["show_in_sidebar"])
            self.assertIn(filtered[key]["url_path"], filtered)
        self.assertFalse(self.policy.allows(self.connection.user, "lovelace"))
        self.policy.users = {}
        filtered = self.policy.filter_panels(self.connection.user, panels)
        for key in ("home", "lovelace"):
            self.assertEqual(filtered[key]["url_path"], "oidc-my-access")
            self.assertFalse(filtered[key]["show_in_sidebar"])
        self.assertNotIn("home", [panel["url_path"] for panel in filtered.values()])
        self.assertEqual(panels["home"]["url_path"], "home")

    def test_dashboard_list_filters_send_result(self):
        def original(hass, connection, message):
            connection.send_result(
                1, [{"url_path": "dashboard-child"}, {"url_path": "secret"}]
            )

        module.wrap_handler("lovelace/dashboards/list", original, self.policy)(
            None, self.connection, {"id": 1}
        )
        self.assertEqual(
            self.connection.responses, [(1, [{"url_path": "dashboard-child"}])]
        )

    def test_admin_unknown_user_and_role_union(self):
        self.assertTrue(self.policy.allows(Connection(True).user, "secret"))
        self.assertFalse(
            self.policy.allows(
                SimpleNamespace(id="unknown", is_admin=False), "dashboard-child"
            )
        )
        self.policy.users["child"].append("overview")
        self.assertTrue(self.policy.allows(self.connection.user, None))
        self.policy.roles["overview"] = ["*"]
        self.assertTrue(self.policy.allows(self.connection.user, "new-dashboard"))


if __name__ == "__main__":
    unittest.main()
