"""Apply and restore instance-wide HA permissions for scoped RBAC roles."""

import asyncio

from homeassistant.helpers.storage import Store

from .metadata import user_details

SCOPE_GROUPS = {
    "read_only": "system-read-only",
    "user": "system-users",
    "admin": "system-admin",
}
PRIORITY = {"read_only": 1, "user": 2, "admin": 3}


class ScopeManager:
    """Keep original group assignments so removing scopes can restore them."""

    def __init__(self, hass, policy, groups_known=None):
        self.hass = hass
        self.policy = policy
        self.groups_known = groups_known or (lambda user: True)
        self.store = Store(hass, 1, "auth_oidc.rbac_original_groups")
        self.original = {}
        self._lock = asyncio.Lock()

    async def async_load(self):
        """Load original groups before applying permissions."""
        self.original = await self.store.async_load() or {}

    def scope_for_user(self, user):
        """Choose highest privilege, failing closed while OIDC metadata is missing."""
        scopes = [
            self.policy.scopes[role]
            for role in self.policy.assigned_roles(user)
            if self.policy.scopes.get(role) in SCOPE_GROUPS
        ]
        target = (
            max(scopes, key=PRIORITY.__getitem__)
            if scopes and self.policy.enabled
            else None
        )
        # Existing group-managed users remain read-only until a fresh
        # OIDC login provides memberships after restart.
        has_group_scopes = any(
            self.policy.scopes.get(role) in SCOPE_GROUPS
            for role in self.policy.oidc_groups
        )
        if (
            not target
            and self.policy.enabled
            and user.id in self.original
            and has_group_scopes
            and not self.groups_known(user)
        ):
            target = "read_only"
        return target

    async def async_reconcile(self):
        """Apply the highest matching scope and restore removed assignments."""
        async with self._lock:
            for user in await self.hass.auth.async_get_users():
                if user.is_owner or user.system_generated:
                    continue
                target = self.scope_for_user(user)
                current = [group.id for group in user.groups]
                if target:
                    if user.id not in self.original:
                        baseline = next(
                            (
                                [details["rbac_initial_group"]]
                                for details in user_details(self.hass, user)
                                if "rbac_initial_group" in details
                            ),
                            current,
                        )
                        self.original[user.id] = baseline
                        # Persist the restore point before changing HA permissions.
                        await self.store.async_save(self.original)
                        for details in user_details(self.hass, user):
                            details.pop("rbac_initial_group", None)
                    groups = [SCOPE_GROUPS[target]]
                elif user.id in self.original:
                    groups = self.original[user.id]
                else:
                    continue
                if current != groups:
                    await self.hass.auth.async_update_user(user, group_ids=groups)
                if not target:
                    del self.original[user.id]
                    await self.store.async_save(self.original)
