"""Self-service groups, roles and dashboards are restricted to the caller."""

from types import SimpleNamespace

import pytest
from homeassistant.components.frontend import DATA_PANELS
from probatio import MultipleInvalid

from custom_components.auth_oidc.profile import websocket_profile

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry


def profile(hass, user, **message):
    results = []
    connection = SimpleNamespace(
        user=user, send_result=lambda *args: results.append(args)
    )
    websocket_profile(
        hass, connection, {"id": 1, "type": "auth_oidc/profile", **message}
    )
    return results[0][1]


async def test_profile_returns_own_groups_roles_and_assigned_dashboards(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    other = await hass.auth.async_create_user("Other")
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    credential = provider.async_create_credentials({"sub": "guest"})
    await hass.auth.async_link_user(user, credential)
    provider._user_meta["guest"] = {"groups": ["wirte"]}
    provider._user_meta["other"] = {
        "groups": ["private-group"],
        "access_token": "must-not-leak",
    }
    settings = {
        "enabled": True,
        "roles": {"Wirte": ["lovelace"], "Secret": ["secret"]},
        "users": {user.id: ["Wirte"], other.id: ["Secret"]},
        "oidc_groups": {"Wirte": ["wirte"], "Secret": ["private-group"]},
        "scopes": {},
    }
    hass.config_entries.async_update_entry(entry, options={"rbac": settings})
    await hass.async_block_till_done()
    data = profile(hass, user)
    assert data["user"]["id"] == user.id
    assert data["oidc_groups"] == ["wirte"]
    assert data["oidc_status"] == "known"
    assert data["roles"] == [
        {
            "name": "Wirte",
            "scope": "dashboard_only",
            "direct": True,
            "matching_groups": ["wirte"],
        }
    ]
    assert "Secret" not in repr(data)
    assert "private-group" not in repr(data)
    assert "must-not-leak" not in repr(data)
    assert other.id not in repr(data)
    assert "oidc-my-access" in hass.data[DATA_PANELS]
    assert not hass.data[DATA_PANELS]["oidc-my-access"].require_admin


async def test_profile_distinguishes_missing_login_from_empty_groups(hass):
    with mock_oidc_responses():
        await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    assert profile(hass, user)["oidc_status"] == "not_linked"
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    credential = provider.async_create_credentials({"sub": "guest"})
    await hass.auth.async_link_user(user, credential)
    assert profile(hass, user)["oidc_status"] == "login_required"
    provider._user_meta["guest"] = {"groups": []}
    assert profile(hass, user)["oidc_status"] == "known"
    assert profile(hass, user)["oidc_groups"] == []


async def test_profile_schema_rejects_selecting_other_users(hass):
    with mock_oidc_responses():
        await async_add_entry(hass)
    _, schema = hass.data["websocket_api"]["auth_oidc/profile"]
    with pytest.raises(MultipleInvalid):
        schema({"id": 1, "type": "auth_oidc/profile", "user_id": "someone-else"})


async def test_profile_reports_admin_only_dashboard_conflicts(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    panel = SimpleNamespace(
        component_name="lovelace",
        sidebar_title="Wirte",
        require_admin=True,
        show_in_sidebar=True,
    )
    hass.data[DATA_PANELS]["wirte"] = panel
    settings = {
        "enabled": True,
        "roles": {"Wirte": ["wirte"]},
        "users": {user.id: ["Wirte"]},
        "oidc_groups": {},
    }
    hass.config_entries.async_update_entry(entry, options={"rbac": settings})
    await hass.async_block_till_done()
    assert profile(hass, user)["dashboards"] == [
        {"path": "wirte", "title": "Wirte", "admin_only": True, "show_in_sidebar": True}
    ]
    assert profile(hass, user, include_dashboards=False)["dashboards"] == []


async def test_native_profile_route_remains_available_to_dashboard_only_users(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    settings = {
        "enabled": True,
        "roles": {"Guest": []},
        "users": {user.id: ["Guest"]},
        "oidc_groups": {},
        "scopes": {"Guest": "dashboard_only"},
    }
    hass.config_entries.async_update_entry(entry, options={"rbac": settings})
    await hass.async_block_till_done()
    results = []
    connection = SimpleNamespace(hass=hass, user=user, send_message=results.append)
    hass.data["websocket_api"]["get_panels"][0](
        hass, connection, {"id": 1, "type": "get_panels"}
    )
    panels = results[0]["result"]
    assert panels["profile"]["url_path"] == "profile"
    assert panels["profile"]["component_name"] == "profile"
    assert "notfound" in panels
    assert "oidc-my-access" in panels
    assert "config" not in panels
    assert "history" not in panels
