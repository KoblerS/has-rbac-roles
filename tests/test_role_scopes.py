"""Instance-wide scopes, restoration, owners and live OIDC changes."""

from custom_components.auth_oidc.rbac import KEY

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry


async def update(hass, entry, settings):
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "rbac": settings}
    )
    await hass.async_block_till_done()


async def test_scopes_change_real_ha_groups_highest_wins_and_restore(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    owner = await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    original = [group.id for group in user.groups]
    settings = {
        "enabled": True,
        "roles": {"Guest": ["lovelace"], "Power": []},
        "users": {user.id: ["Guest"], owner.id: ["Guest"]},
        "oidc_groups": {},
        "scopes": {"Guest": "read_only", "Power": "admin"},
    }
    await update(hass, entry, settings)
    assert [group.id for group in user.groups] == ["system-read-only"]
    assert owner.is_owner and owner.is_admin
    assert not user.permissions.check_entity("light.example", "control")
    settings = {**settings, "users": {user.id: ["Guest", "Power"]}}
    await update(hass, entry, settings)
    assert user.is_admin
    assert hass.data[KEY].allows(user, "any-dashboard")
    settings = {**settings, "scopes": {"Guest": "user", "Power": "dashboard_only"}}
    await update(hass, entry, settings)
    assert not user.is_admin
    assert [group.id for group in user.groups] == ["system-users"]
    settings = {**settings, "enabled": False}
    await update(hass, entry, settings)
    assert [group.id for group in user.groups] == original
    assert user.id not in hass.data["auth_oidc_scope_manager"].original


async def test_oidc_group_scope_refreshes_at_login_event_and_unknown_is_read_only(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("OIDC guest")
    original = [group.id for group in user.groups]
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    credential = provider.async_create_credentials({"sub": "scoped-sub"})
    await hass.auth.async_link_user(user, credential)
    provider._user_meta["scoped-sub"] = {"groups": ["power"]}
    settings = {
        "enabled": True,
        "roles": {"Power": []},
        "users": {},
        "oidc_groups": {"Power": ["power"]},
        "scopes": {"Power": "admin"},
    }
    await update(hass, entry, settings)
    assert user.is_admin
    provider._user_meta.clear()
    await hass.data["auth_oidc_scope_manager"].async_reconcile()
    assert [group.id for group in user.groups] == ["system-read-only"]
    provider._user_meta["scoped-sub"] = {"groups": []}
    hass.bus.async_fire("auth_oidc_groups_updated")
    await hass.async_block_till_done()
    assert [group.id for group in user.groups] == original


async def test_scope_selection_is_saved_and_legacy_roles_remain_dashboard_only(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "add_role"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "name": "ReadOnly",
            "scope": "read_only",
            "dashboards": ["lovelace"],
            "users": [],
            "oidc_groups": [],
        },
    )
    assert entry.options["rbac"]["scopes"] == {"ReadOnly": "read_only"}


async def test_new_oidc_account_is_read_only_before_issuing_tokens(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    settings = {
        "enabled": True,
        "roles": {"Guest": ["lovelace"]},
        "users": {},
        "oidc_groups": {"Guest": ["visitors"]},
        "scopes": {"Guest": "read_only"},
    }
    await update(hass, entry, settings)
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    provider._user_meta["new-sub"] = {
        "groups": ["visitors"],
        "role": "system-users",
        "display_name": "Guest",
    }
    credential = provider.async_create_credentials({"sub": "new-sub"})
    user = await hass.auth.async_get_or_create_user(credential)
    assert [group.id for group in user.groups] == ["system-read-only"]
    await hass.async_block_till_done()
    assert hass.data["auth_oidc_scope_manager"].original[user.id] == ["system-users"]
    await update(hass, entry, {**settings, "enabled": False})
    assert [group.id for group in user.groups] == ["system-users"]
