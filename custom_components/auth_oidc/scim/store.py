"""Durable SCIM resources linked by verified-provider OIDC subjects, never names."""

import asyncio
import hashlib
import uuid
from copy import deepcopy

from homeassistant.const import EVENT_PANELS_UPDATED
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .model import SCIMError, apply_patch, validate_group, validate_user


class SCIMStore:
    """Manage only SCIM-created/adopted accounts and core group memberships."""

    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.storage = Store(hass, 1, f"auth_oidc.scim_{entry.entry_id}", private=True)
        self.data = {"users": {}, "groups": {}}
        self._lock = asyncio.Lock()

    async def async_load(self):
        """Load resources before RBAC starts resolving group memberships."""
        self.data = await self.storage.async_load() or {"users": {}, "groups": {}}

    def managed(self, user_id):
        """Include deleted account tombstones to prevent stale OIDC grants."""
        return user_id in self.data["users"]

    def groups_for_user(self, user_id):
        """SCIM is authoritative for users it manages, even with no groups."""
        user = self.data["users"].get(user_id, {})
        if user.get("deleted") or not user.get("attributes", {}).get("active", False):
            return []
        return sorted(
            group["attributes"]["displayName"]
            for group in self.data["groups"].values()
            if any(
                item["value"] == user_id
                for item in group["attributes"].get("members", [])
            )
        )

    def get(self, resource_type, resource_id):
        """Return a live managed resource; tombstones are not exposed."""
        item = self.data[resource_type.lower()].get(resource_id)
        if item is None or item.get("deleted"):
            raise SCIMError(404, "Resource not found")
        return item

    def records(self, resource_type):
        """List only resources managed by this integration entry."""
        return [
            item
            for item in self.data[resource_type.lower()].values()
            if not item.get("deleted")
        ]

    async def _notify(self):
        await self.storage.async_save(deepcopy(self.data))
        manager = self.hass.data.get("auth_oidc_scope_manager")
        if manager is not None:
            await manager.async_reconcile()
        self.hass.bus.async_fire(EVENT_PANELS_UPDATED)

    async def _ha_user(self, resource_id):
        user = await self.hass.auth.async_get_user(resource_id)
        if user is None:
            raise SCIMError(404, "HA account no longer exists")
        if user.is_owner or user.system_generated:
            raise SCIMError(
                403, "Owner and system-generated accounts cannot be SCIM-managed"
            )
        return user

    async def _subject(self, raw_subject):
        runtime = self.hass.data.get("auth_oidc_runtime")
        if runtime is None:
            raise SCIMError(503, "OIDC provider is not ready")
        discovery = await runtime.client._fetch_discovery_document()  # pylint: disable=protected-access
        subject = hashlib.sha256(
            f"{discovery['issuer']}.{raw_subject}".encode()
        ).hexdigest()
        return runtime.provider, subject

    def _unique(self, resource_type, attributes, exclude=None):
        field = "userName" if resource_type == "Users" else "displayName"
        for item in self.records(resource_type):
            if item["id"] == exclude:
                continue
            if item["attributes"][field].casefold() == attributes[field].casefold():
                raise SCIMError(409, "Resource name already exists", "uniqueness")
            external = attributes.get("externalId")
            if external and item["attributes"].get("externalId") == external:
                raise SCIMError(409, "externalId already exists", "uniqueness")

    async def create(self, resource_type, body):
        """Provision an OIDC-linked account or a group of managed accounts."""
        async with self._lock:
            attributes = (
                validate_user(body)
                if resource_type == "Users"
                else validate_group(body)
            )
            self._unique(resource_type, attributes)
            if resource_type == "Users":
                provider, subject = await self._subject(attributes["externalId"])
                credential = next(
                    (
                        item
                        for item in await provider.async_credentials()
                        if item.data.get("sub") == subject
                    ),
                    None,
                )
                user = (
                    await self.hass.auth.async_get_user_by_credentials(credential)
                    if credential
                    else None
                )
                if user is not None:
                    await self._ha_user(user.id)
                    if self.managed(user.id) and not self.data["users"][user.id].get(
                        "deleted"
                    ):
                        raise SCIMError(
                            409, "OIDC identity is already provisioned", "uniqueness"
                        )
                else:
                    if not any(
                        item.is_owner for item in await self.hass.auth.async_get_users()
                    ):
                        raise SCIMError(503, "Set up the HA owner before provisioning")
                    default = self.entry.options.get("scim", {}).get(
                        "default_scope", "read_only"
                    )
                    group = "system-users" if default == "user" else "system-read-only"
                    user = await self.hass.auth.async_create_user(
                        attributes.get("displayName") or attributes["userName"],
                        group_ids=[group],
                    )
                    credential = credential or provider.async_create_credentials(
                        {"sub": subject}
                    )
                    await self.hass.auth.async_link_user(user, credential)
                resource_id = user.id
                await self.hass.auth.async_update_user(
                    user,
                    name=attributes.get("displayName") or attributes["userName"],
                    is_active=attributes["active"],
                )
                item = self._new_record(resource_id, attributes)
                item["subject"] = subject
            else:
                for member in attributes["members"]:
                    self.get("Users", member["value"])
                resource_id = uuid.uuid4().hex
                item = self._new_record(resource_id, attributes)
            self.data[resource_type.lower()][resource_id] = item
            await self._notify()
            return deepcopy(item)

    @staticmethod
    def _new_record(resource_id, attributes):
        now = dt_util.utcnow().isoformat()
        return {
            "id": resource_id,
            "attributes": attributes,
            "created": now,
            "modified": now,
        }

    async def update(self, resource_type, resource_id, body, patch=False):
        """Validate a complete candidate before updating HA or memberships."""
        async with self._lock:
            item = self.get(resource_type, resource_id)
            candidate = (
                apply_patch(item["attributes"], body, resource_type) if patch else body
            )
            attributes = (
                validate_user(candidate)
                if resource_type == "Users"
                else validate_group(candidate)
            )
            self._unique(resource_type, attributes, resource_id)
            if resource_type == "Users":
                if attributes["externalId"] != item["attributes"]["externalId"]:
                    raise SCIMError(
                        400, "externalId/OIDC subject is immutable", "mutability"
                    )
                user = await self._ha_user(resource_id)
                await self.hass.auth.async_update_user(
                    user,
                    name=attributes.get("displayName") or attributes["userName"],
                    is_active=attributes["active"],
                )
            else:
                for member in attributes["members"]:
                    self.get("Users", member["value"])
            item["attributes"] = attributes
            item["modified"] = dt_util.utcnow().isoformat()
            await self._notify()
            return deepcopy(item)

    async def delete(self, resource_type, resource_id):
        """Delete groups; deactivate users and retain identity tombstones."""
        async with self._lock:
            item = self.get(resource_type, resource_id)
            if resource_type == "Users":
                user = await self._ha_user(resource_id)
                await self.hass.auth.async_update_user(user, is_active=False)
                item["attributes"]["active"] = False
                item["deleted"] = True
                item["modified"] = dt_util.utcnow().isoformat()
                for group in self.data["groups"].values():
                    group["modified"] = dt_util.utcnow().isoformat()
                    group["attributes"]["members"] = [
                        member
                        for member in group["attributes"].get("members", [])
                        if member["value"] != resource_id
                    ]
            else:
                del self.data["groups"][resource_id]
            await self._notify()
