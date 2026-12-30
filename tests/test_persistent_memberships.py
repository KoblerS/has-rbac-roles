"""Verified memberships survive restarts without persisting authentication tokens."""

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.auth_oidc.provider import InvalidAuthError, OpenIDAuthProvider
from custom_components.auth_oidc.stores.memberships import MembershipCache
from custom_components.auth_oidc.stores.state_store import StateStore

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry


async def test_memberships_survive_provider_recreation_and_preserve_permissions(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    user = await hass.auth.async_create_user("Guest")
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    credential = provider.async_create_credentials({"sub": "verified-sub"})
    await hass.auth.async_link_user(user, credential)
    state = provider._state_store.create_state(
        "https://ha.example/auth/authorize", "127.0.0.1"
    )
    details = {
        "sub": "verified-sub",
        "groups": ["wirte"],
        "role": "system-users",
        "display_name": "Guest",
        "username": "guest",
    }
    provider._state_store.set_userinfo_for_state(state, details)
    assert provider.get_subject(state, "127.0.0.1") == "verified-sub"
    await provider.async_get_or_create_credentials({"sub": "verified-sub"})
    settings = {
        "enabled": True,
        "roles": {"Wirte": ["wirte"]},
        "users": {},
        "oidc_groups": {"Wirte": ["wirte"]},
        "scopes": {"Wirte": "user"},
    }
    hass.config_entries.async_update_entry(entry, options={"rbac": settings})
    await hass.async_block_till_done()
    from custom_components.auth_oidc.config.ui_flow import (
        convert_ui_config_entry_to_internal_format,
    )

    replacement = OpenIDAuthProvider(
        hass,
        provider.store,
        convert_ui_config_entry_to_internal_format(dict(entry.data)),
        StateStore(hass),
    )
    await replacement.async_initialize()
    assert replacement.dashboard_user_details("verified-sub")["groups"] == ["wirte"]
    assert (
        replacement.dashboard_user_details("verified-sub")["groups_source"]
        == "persisted"
    )
    assert replacement._user_meta == {}
    # Recreate only the provider, as on restart; existing HA user credentials remain.
    hass.auth._providers[("auth_oidc", "default")] = replacement
    from custom_components.auth_oidc.rbac import KEY

    policy = hass.data[KEY]
    assert policy.assigned_roles(user) == {"Wirte"}
    assert policy.allows(user, "wirte")
    startup = MembershipCache(
        hass, convert_ui_config_entry_to_internal_format(dict(entry.data))
    )
    await startup.async_load()
    hass.data["auth_oidc_startup_memberships"] = startup
    hass.auth._providers.pop(("auth_oidc", "default"))
    assert policy.assigned_roles(user) == {"Wirte"}
    assert policy.allows(user, "wirte")
    hass.auth._providers[("auth_oidc", "default")] = replacement
    await hass.data["auth_oidc_scope_manager"].async_reconcile()
    assert [group.id for group in user.groups] == ["system-users"]
    with pytest.raises(InvalidAuthError):
        await replacement.async_get_or_create_credentials({"sub": "verified-sub"})
    # The next successful login can remove a membership, including an empty claim.
    state = replacement._state_store.create_state(
        "https://ha.example/auth/authorize", "127.0.0.1"
    )
    replacement._state_store.set_userinfo_for_state(state, {**details, "groups": []})
    replacement.get_subject(state, "127.0.0.1")
    await replacement.async_get_or_create_credentials({"sub": "verified-sub"})
    assert not policy.allows(user, "wirte")
    cache = MembershipCache(
        hass, convert_ui_config_entry_to_internal_format(dict(entry.data))
    )
    await cache.async_load()
    assert cache.get("verified-sub")["groups"] == []
    assert set(cache.get("verified-sub")) == {"groups", "verified_at"}


async def test_cached_groups_are_bound_to_client_and_provider(hass):
    config = {"discovery_url": "https://issuer/realms/one/discovery", "client_id": "ha"}
    cache = MembershipCache(hass, config)
    await cache.async_load()
    cache.update("subject", ["wirte"])
    await cache.async_save()
    for changed in [
        {**config, "client_id": "other"},
        {**config, "discovery_url": "https://other/discovery"},
    ]:
        other = MembershipCache(hass, changed)
        await other.async_load()
        assert other.get("subject") == {}
    restored = MembershipCache(hass, config)
    await restored.async_load()
    assert restored.get("subject")["groups"] == ["wirte"]


async def test_pending_login_rejected_if_client_context_changes_while_saving(hass):
    with mock_oidc_responses():
        await async_add_entry(hass)
    provider = hass.auth.get_auth_provider("auth_oidc", "default")
    provider._user_meta["pending"] = {
        "sub": "pending",
        "display_name": "Pending",
        "username": "pending",
        "role": "system-users",
    }
    provider._meta_context["pending"] = provider._memberships.context

    async def change_context():
        provider.update_membership_context(
            {"discovery_url": "https://other/discovery", "client_id": "other"}
        )

    with (
        patch.object(
            provider._memberships,
            "async_save",
            new=AsyncMock(side_effect=change_context),
        ),
        pytest.raises(InvalidAuthError, match="configuration changed"),
    ):
        await provider.async_get_or_create_credentials({"sub": "pending"})
