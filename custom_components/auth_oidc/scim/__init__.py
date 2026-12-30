"""Optional SCIM provisioning with durable, authoritative group memberships."""

from .api import SCIMView
from .store import SCIMStore


async def async_setup_scim(hass, entry):
    """Load managed identities before RBAC and register the provisioning API."""
    store = SCIMStore(hass, entry)
    await store.async_load()
    hass.data["auth_oidc_scim"] = store
    hass.http.register_view(SCIMView(store))
