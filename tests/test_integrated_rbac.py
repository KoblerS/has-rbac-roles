"""Combined OIDC and dashboard configuration, migration and access tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.auth_oidc.rbac import KEY, groups_for_user
from custom_components.auth_oidc.tools.oidc_client import OIDCClient

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry


async def test_combined_menu_saves_roles_and_live_enforcement(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    assert not hass.data[KEY].enabled
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    assert not user.is_admin
    assert not user.is_owner
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == FlowResultType.MENU
    assert "authentication" in result["menu_options"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_role"}
    )
    assert result["step_id"] == "role"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "Guest",
            "dashboards": ["lovelace"],
            "users": [user.id],
            "oidc_groups": ["visitors"],
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["rbac"]["roles"] == {"Guest": ["lovelace"]}
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "access_control"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"enabled": True}
    )
    await hass.async_block_till_done()
    assert hass.data[KEY].enabled
    assert hass.data[KEY].allows(user, "lovelace")
    errors = []
    connection = SimpleNamespace(
        user=user, send_error=lambda *args: errors.append(args)
    )
    handler = hass.data["websocket_api"]["lovelace/config"][0]
    handler(hass, connection, {"id": 7, "url_path": "secret"})
    assert errors[0][1] == "unauthorized"


async def test_legacy_entry_import_is_once_only(hass):
    legacy = MockConfigEntry(
        domain="dashboard_rbac",
        data={
            "roles": {"Guest": ["guest"]},
            "users": {},
            "oidc_groups": {"Guest": ["visitors"]},
        },
    )
    legacy.add_to_hass(hass)
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    assert entry.options["rbac"]["enabled"]
    assert entry.options["rbac"]["oidc_groups"] == {"Guest": ["visitors"]}
    assert hass.data[KEY].roles == {"Guest": ["guest"]}
    hass.config_entries.async_update_entry(legacy, data={"roles": {"Different": ["*"]}})
    assert entry.options["rbac"]["roles"] == {"Guest": ["guest"]}


async def test_groups_use_own_credential_and_current_login_metadata(hass):
    with mock_oidc_responses():
        await async_add_entry(hass)
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    user = SimpleNamespace(
        id="local-user",
        credentials=[
            SimpleNamespace(
                auth_provider_type="auth_oidc",
                auth_provider_id="default",
                data={"sub": "subject"},
            )
        ],
    )
    provider._user_meta["subject"] = {"groups": ["visitors"]}
    assert groups_for_user(hass, user) == {"visitors"}
    user.credentials[0].auth_provider_id = "other"
    assert groups_for_user(hass, user) == set()
    user.credentials[0].auth_provider_id = "default"
    provider._user_meta["subject"] = {"groups": []}
    assert groups_for_user(hass, user) == set()


@pytest.mark.parametrize(
    ("groups", "expected"),
    [
        (["second-user"], "system-users"),
        (["readonly-two"], "system-read-only"),
        (["second-admin", "readonly-two"], "system-admin"),
        (["unknown"], "invalid"),
    ],
)
async def test_multiple_login_groups_and_precedence(hass, groups, expected):
    client = OIDCClient(
        hass,
        "https://issuer/discovery",
        "client",
        "openid profile groups",
        roles={
            "user": ["first-user", "second-user"],
            "admin": ["first-admin", "second-admin"],
            "read_only": ["readonly-one", "readonly-two"],
        },
    )
    with patch.object(
        client,
        "_fetch_discovery_document",
        AsyncMock(return_value={"issuer": "https://issuer"}),
    ):
        details = await client.parse_user_details(
            {"sub": "subject", "groups": groups}, "access"
        )
    assert details["role"] == expected
    assert details["groups"] == groups
