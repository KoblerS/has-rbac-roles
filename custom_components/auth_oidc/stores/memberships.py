"""Persist verified group membership for existing Home Assistant sessions."""

import asyncio
import hashlib
import json
from copy import deepcopy

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util


class MembershipCache:
    """Keep group names, never raw tokens, names or client secrets."""

    def __init__(self, hass, config):
        self.store = Store(hass, 1, "auth_oidc.group_memberships", private=True)
        self.data = {}
        self._lock = asyncio.Lock()
        self.context = ""
        self.set_context(config)

    def set_context(self, config):
        """Bind snapshots to the configured provider, client and group claim."""
        claims = config.get("claims", {})
        identity = [
            config.get("discovery_url", "").rstrip("/"),
            config.get("client_id", ""),
            claims.get("groups", "groups"),
        ]
        context = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        changed = context != self.context
        self.context = context
        return changed

    async def async_load(self):
        """Load verified snapshots before assigning permissions at startup."""
        self.data = await self.store.async_load() or {}

    def update(self, subject, groups):
        """Record only a validated OIDC login's exact group names."""
        self.data.setdefault(self.context, {})[subject] = {
            "groups": sorted({group for group in groups if isinstance(group, str)}),
            "verified_at": dt_util.utcnow().isoformat(),
        }

    def get(self, subject):
        """Resolve a snapshot only within the current identity-provider context."""
        return self.data.get(self.context, {}).get(subject, {})

    async def async_save(self):
        """Save the snapshot before completing the HA login flow."""
        async with self._lock:
            await self.store.async_save(deepcopy(self.data))
