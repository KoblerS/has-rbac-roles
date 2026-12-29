"""Live credential updates preserve sessions and invalidate old login states."""

from unittest.mock import AsyncMock, patch

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry


async def test_credentials_apply_without_restart_and_old_states_cannot_finish(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    runtime = hass.data["auth_oidc_runtime"]
    old = runtime.client
    provider = runtime.provider
    owner = await hass.auth.async_create_user("Owner")
    state = runtime.states.create_state(
        "https://ha.example/auth/authorize", "127.0.0.1"
    )
    flow = {"code_verifier": "verifier", "nonce": "nonce"}
    assert runtime.states.set_flow_for_state(state, flow, "127.0.0.1")
    with patch.object(old, "async_close", new_callable=AsyncMock) as close:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "credentials"}
        )
        await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                "client_id": "live-client",
                "client_type": "confidential",
                "client_secret": "live-secret",
            },
        )
        await hass.async_block_till_done()
        close.assert_awaited_once()
    assert runtime.client is not old
    assert runtime.client.client_id == "live-client"
    assert runtime.client.client_secret == "live-secret"
    assert all(view.oidc_client is runtime.client for view in runtime.views)
    assert not runtime.states.set_userinfo_for_state(state, {"sub": "old"})
    assert runtime.states.pop_userinfo_for_state(state, "127.0.0.1") is None
    assert runtime.provider is provider
    assert await hass.auth.async_get_user(owner.id) is owner


async def test_rbac_only_edits_do_not_swap_client_or_cancel_login(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    runtime = hass.data["auth_oidc_runtime"]
    client = runtime.client
    state = runtime.states.create_state(
        "https://ha.example/auth/authorize", "127.0.0.1"
    )
    settings = {**entry.options["rbac"], "roles": {"Guest": ["lovelace"]}}
    hass.config_entries.async_update_entry(entry, options={"rbac": settings})
    await hass.async_block_till_done()
    assert runtime.client is client
    assert state in runtime.states.get_data()


async def test_authentication_options_update_provider_without_reloading(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    runtime = hass.data["auth_oidc_runtime"]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "authentication"}
    )
    await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "enable_user_linking": True,
            "require_existing_user": True,
            "enable_groups": True,
            "admin_group": ["live-admin"],
            "user_group": ["live-user"],
        },
    )
    await hass.async_block_till_done()
    assert runtime.provider.user_linking
    assert runtime.provider.require_existing_user
    assert runtime.client.admin_role == ["live-admin"]
    assert runtime.client.user_role == ["live-user"]
