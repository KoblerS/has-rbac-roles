"""SCIM protocol, identity ownership, durable groups and session revocation."""

import hashlib
from unittest.mock import AsyncMock

import pytest

from custom_components.auth_oidc.profile import membership_info
from custom_components.auth_oidc.rbac.metadata import user_details
from custom_components.auth_oidc.scim.api import discovery, resource
from custom_components.auth_oidc.scim.model import (
    BASE_PATH,
    PATCH_SCHEMA,
    SCIMError,
    apply_patch,
    list_response,
    validate_group,
    validate_user,
)
from custom_components.auth_oidc.scim.store import SCIMStore

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry

USER = {"userName": "staff", "externalId": "subject-123"}


def patch(*operations):
    return {"schemas": [PATCH_SCHEMA], "Operations": list(operations)}


@pytest.fixture
async def scim(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    await hass.auth.async_create_user("Owner")
    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            "scim": {
                "enabled": True,
                "token_hash": hashlib.sha256(b"provisioning").hexdigest(),
            },
        },
    )
    # Exact issuer mapping is tested independently of the discovery network.
    store = hass.data["auth_oidc_scim"]
    provider = hass.data["auth_oidc_runtime"].provider
    store._subject = AsyncMock(
        side_effect=lambda sub: (
            provider,
            hashlib.sha256(f"issuer.{sub}".encode()).hexdigest(),
        )
    )
    return store


async def test_identity_groups_persistence_and_deactivation(hass, scim):
    item = await scim.create("Users", USER)
    user = await hass.auth.async_get_user(item["id"])
    assert not user.is_admin
    assert user.is_active
    assert (
        user.credentials[0].data["sub"]
        == hashlib.sha256(b"issuer.subject-123").hexdigest()
    )
    group = await scim.create(
        "Groups", {"displayName": "staff", "members": [{"value": user.id}]}
    )
    assert scim.groups_for_user(user.id) == ["staff"]
    assert next(iter(user_details(hass, user)))["groups_source"] == "scim"
    assert membership_info(hass, user)["oidc_groups_source"] == "scim"
    await scim.update(
        "Groups",
        group["id"],
        patch({"op": "remove", "path": f'members[value eq "{user.id}"]'}),
        patch=True,
    )
    assert next(iter(user_details(hass, user)))["groups"] == []
    await scim.update(
        "Groups",
        group["id"],
        patch({"op": "add", "path": "members", "value": [{"value": user.id}]}),
        patch=True,
    )
    restored = SCIMStore(hass, scim.entry)
    await restored.async_load()
    assert restored.groups_for_user(user.id) == ["staff"]
    refresh = await hass.auth.async_create_refresh_token(
        user, client_id="https://example.org/"
    )
    access = hass.auth.async_create_access_token(refresh)
    assert hass.auth.async_validate_access_token(access) is not None
    await scim.update("Users", user.id, {**USER, "active": False})
    assert hass.auth.async_validate_access_token(access) is None
    assert not user.is_active
    assert hass.auth.async_get_refresh_token(refresh.id) is None
    assert scim.groups_for_user(user.id) == []
    await scim.update(
        "Users", user.id, {**USER, "active": True, "displayName": "Staff"}
    )
    assert user.is_active and user.name == "Staff"
    await scim.delete("Users", user.id)
    assert scim.managed(user.id) and scim.records("Users") == []
    assert scim.groups_for_user(user.id) == []
    assert scim.get("Groups", group["id"])["attributes"]["members"] == []
    with pytest.raises(SCIMError):
        scim.get("Users", user.id)
    recreated = await scim.create("Users", USER)
    assert recreated["id"] == user.id
    await scim.delete("Groups", group["id"])
    assert scim.records("Groups") == []


async def test_no_name_takeover_owner_protection_and_conflicts(hass, scim):
    local = await hass.auth.async_create_user("staff")
    item = await scim.create("Users", USER)
    assert item["id"] != local.id
    for body in [
        USER,
        {**USER, "externalId": "different"},
        {**USER, "userName": "other"},
    ]:
        with pytest.raises(SCIMError) as error:
            await scim.create("Users", body)
        assert error.value.status == 409
    with pytest.raises(SCIMError):
        await scim.update("Users", item["id"], {**USER, "externalId": "different"})
    with pytest.raises(SCIMError):
        await scim.create(
            "Groups", {"displayName": "staff", "members": [{"value": local.id}]}
        )
    group = await scim.create("Groups", {"displayName": "staff"})
    with pytest.raises(SCIMError):
        await scim.create("Groups", {"displayName": "STAFF"})
    with pytest.raises(SCIMError):
        await scim.update(
            "Groups",
            group["id"],
            {"displayName": "staff", "members": [{"value": local.id}]},
        )
    owner = next(user for user in await hass.auth.async_get_users() if user.is_owner)
    provider, subject = await scim._subject("owner")
    await hass.auth.async_link_user(
        owner, provider.async_create_credentials({"sub": subject})
    )
    with pytest.raises(SCIMError) as error:
        await scim.create("Users", {"userName": "owner", "externalId": "owner"})
    assert error.value.status == 403
    with pytest.raises(SCIMError):
        await scim._ha_user("missing")
    # Existing exact OIDC credentials can be adopted without username linking.
    provider, subject = await scim._subject("existing")
    await hass.auth.async_link_user(
        local, provider.async_create_credentials({"sub": subject})
    )
    assert (
        await scim.create("Users", {"userName": "adopted", "externalId": "existing"})
    )["id"] == local.id


async def test_http_protocol_and_token_rotation(hass, hass_client_no_auth, scim):
    client = await hass_client_no_auth()
    headers = {"Authorization": "Bearer provisioning"}

    async def request(method, path, body=None, status=200, auth=headers):
        response = await client.request(
            method, BASE_PATH + path, headers=auth, json=body
        )
        assert response.status == status, await response.text()
        return await response.json() if status != 204 else None

    await request("GET", "/Users", status=401, auth={})
    for endpoint in [
        "ServiceProviderConfig",
        "ResourceTypes",
        "ResourceTypes/User",
        "Schemas",
        "Schemas/urn:ietf:params:scim:schemas:core:2.0:User",
    ]:
        await request("GET", "/" + endpoint)
    await request("GET", "/unknown", status=404)
    await request("GET", "/Users/a/b", status=404)
    await request("GET", "/Users/missing", status=404)
    item = await request("POST", "/Users", USER, 201)
    identifier = item["id"]
    await request("GET", f"/Users/{identifier}")
    result = await request("GET", "/Users?filter=userName%20eq%20%22staff%22&count=1")
    assert result["totalResults"] == 1
    await request("POST", "/Users/.search", {"filter": 'externalId eq "subject-123"'})
    await request("PUT", f"/Users/{identifier}", {**USER, "displayName": "Staff"})
    await request(
        "PATCH",
        f"/Users/{identifier}",
        patch({"op": "replace", "path": "active", "value": False}),
    )
    await request("PATCH", "/Users", patch(), 405)
    await request("POST", f"/Users/{identifier}", USER, 405)
    await request("POST", "/Users", "invalid", 400)
    await request("GET", "/Users?count=invalid", status=400)
    response = await client.post(BASE_PATH + "/Users", headers=headers, data="{")
    assert response.status == 400
    await request("DELETE", f"/Users/{identifier}", status=204)
    hass.config_entries.async_update_entry(
        scim.entry,
        options={
            **scim.entry.options,
            "scim": {"enabled": True, "token_hash": hashlib.sha256(b"new").hexdigest()},
        },
    )
    await request("GET", "/Users", status=401)
    await request("GET", "/Users", auth={"Authorization": "Bearer new"})
    hass.config_entries.async_update_entry(
        scim.entry, options={**scim.entry.options, "scim": {"enabled": False}}
    )
    await request("GET", "/Users", status=401, auth={"Authorization": "Bearer new"})


async def test_scim_ui_hashes_token_and_preserves_roles(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    original = dict(entry.options["rbac"])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "scim"}
    )
    assert result["step_id"] == "scim"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"enabled": True, "default_scope": "user", "rotate_token": False},
    )
    token = result["description_placeholders"]["token"]
    assert (
        entry.options["scim"]["token_hash"]
        == hashlib.sha256(token.encode()).hexdigest()
    )
    assert token not in str(entry.options)
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert entry.options["rbac"] == original
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "scim"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"enabled": False, "default_scope": "read_only", "rotate_token": False},
    )
    assert result["type"] == "create_entry"


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {**USER, "active": "true"},
        {**USER, "displayName": 2},
        {**USER, "name": []},
        {**USER, "name": {"givenName": 2}},
        {**USER, "emails": ["bad"]},
        {**USER, "password": "bad"},
        {**USER, "externalId": "x" * 257},
    ],
)
def test_invalid_users(body):
    with pytest.raises(SCIMError):
        validate_user(body)


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        {"displayName": "a", "externalId": ""},
        {"displayName": "a", "members": "bad"},
        {"displayName": "a", "members": [None]},
        {"displayName": "a", "members": [{}]},
    ],
)
def test_invalid_groups(body):
    with pytest.raises(SCIMError):
        validate_group(body)


@pytest.mark.parametrize(
    "body",
    [
        None,
        {},
        patch(),
        patch(None),
        patch({"op": "invalid"}),
        patch({"op": "remove"}),
        patch({"op": "add", "value": {"id": "x"}}),
        patch({"op": "add", "path": 2}),
        patch({"op": "replace", "path": 'members[value eq "x"]', "value": []}),
        patch({"op": "remove", "path": "displayName"}),
        patch({"op": "replace", "path": "id", "value": "x"}),
        patch({"op": "replace", "path": "name.bad", "value": "x"}),
    ],
)
def test_invalid_patches(body):
    with pytest.raises(SCIMError):
        apply_patch(
            USER, body, "Groups" if body and "members" in str(body) else "Users"
        )


def test_valid_patch_and_filters():
    assert validate_user(
        {
            **USER,
            "emails": [{"value": "staff@example.org"}],
            "name": {"givenName": "Staff"},
        }
    )["active"]
    candidate = apply_patch(
        USER,
        patch(
            {"op": "add", "value": {"displayName": "Staff"}},
            {"op": "replace", "path": "name.givenName", "value": "Staff"},
            {"op": "remove", "path": "name.givenName"},
            {"op": "remove", "path": "emails"},
        ),
        "Users",
    )
    assert candidate["name"] == {} and candidate["displayName"] == "Staff"
    group = apply_patch(
        {"members": []},
        patch({"op": "add", "value": {"members": [{"value": "a"}]}}),
        "Groups",
    )
    assert group["members"] == [{"value": "a"}]
    resources = [
        {"id": "a", "userName": "STAFF", "active": True},
        {"id": "b", "userName": "other", "active": False},
    ]
    assert (
        list_response(resources, {"filter": 'userName eq "staff"'})["totalResults"] == 1
    )
    assert (
        list_response(resources, {"filter": "active eq false", "count": 0})[
            "totalResults"
        ]
        == 1
    )
    assert (
        list_response(resources, {"startIndex": 2, "count": 1})["Resources"][0]["id"]
        == "b"
    )
    for params in [{"filter": "bad"}, {"filter": 3}, {"count": "bad"}]:
        with pytest.raises(SCIMError):
            list_response(resources, params)
    assert discovery("Schemas/unknown") is None
    assert discovery("ResourceTypes/unknown") is None
    assert (
        resource(
            {"id": "g", "attributes": {}, "created": "now", "modified": "now"}, "Groups"
        )["meta"]["resourceType"]
        == "Group"
    )


async def test_subject_discovery_and_missing_runtime(hass, scim):
    from custom_components.auth_oidc.scim.store import SCIMStore

    real = SCIMStore(hass, scim.entry)
    with mock_oidc_responses():
        provider, subject = await real._subject("raw-subject")
    assert provider is hass.data["auth_oidc_runtime"].provider
    assert len(subject) == 64
    runtime = hass.data.pop("auth_oidc_runtime")
    with pytest.raises(SCIMError) as error:
        await real._subject("subject")
    assert error.value.status == 503
    hass.data["auth_oidc_runtime"] = runtime


async def test_group_changes_reconcile_scopes_and_block_stale_oidc(hass, scim):
    from custom_components.auth_oidc.provider import InvalidAuthError
    from custom_components.auth_oidc.rbac.policy import Policy

    item = await scim.create("Users", USER)
    user = await hass.auth.async_get_user(item["id"])
    manager = hass.data["auth_oidc_scope_manager"]
    manager.policy = Policy(
        {
            "enabled": True,
            "roles": {"Staff": ["dashboard-staff"]},
            "scopes": {"Staff": "user"},
            "users": {},
            "oidc_groups": {"Staff": ["staff"]},
        },
        lambda account: set(scim.groups_for_user(account.id)),
    )
    group = await scim.create(
        "Groups", {"displayName": "staff", "members": [{"value": user.id}]}
    )
    assert [g.id for g in user.groups] == ["system-users"]
    await scim.update("Groups", group["id"], {"displayName": "staff", "members": []})
    assert [g.id for g in user.groups] == ["system-read-only"]
    provider = hass.data["auth_oidc_runtime"].provider
    # A fresh OIDC claim still cannot grant a removed SCIM group.
    provider._user_meta[item["subject"]] = {"groups": ["staff"]}
    assert next(iter(user_details(hass, user)))["groups"] == []
    await scim.delete("Users", user.id)
    with pytest.raises(InvalidAuthError, match="deactivated by SCIM"):
        await provider.async_get_or_create_credentials({"sub": item["subject"]})


async def test_no_owner_and_user_default(hass, scim):
    owners = [user for user in await hass.auth.async_get_users() if user.is_owner]
    for user in owners:
        user.is_owner = False
    with pytest.raises(SCIMError) as error:
        await scim.create("Users", USER)
    assert error.value.status == 503
    owners[0].is_owner = True
    hass.config_entries.async_update_entry(
        scim.entry, options={**scim.entry.options, "scim": {"default_scope": "user"}}
    )
    item = await scim.create("Users", USER)
    user = await hass.auth.async_get_user(item["id"])
    assert [group.id for group in user.groups] == ["system-users"]
    await hass.auth.async_remove_user(user)
    with pytest.raises(SCIMError):
        await scim.delete("Users", user.id)


@pytest.mark.parametrize(
    "op",
    [
        {"op": "add", "value": {"members": "bad"}},
        {"op": "add", "path": "members", "value": "bad"},
        {"op": "replace", "path": "displayName", "value": "Updated"},
        {"op": "remove", "path": "members"},
    ],
)
def test_group_patch_candidates(op):
    candidate = apply_patch(
        {"displayName": "Staff", "members": []}, patch(op), "Groups"
    )
    if op.get("value") == "bad" or "bad" in str(op.get("value")):
        with pytest.raises(SCIMError):
            validate_group(candidate)
    else:
        assert validate_group(candidate)
