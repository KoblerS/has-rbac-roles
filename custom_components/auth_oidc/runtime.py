"""Apply OIDC configuration changes without rebuilding HA authentication."""

from copy import deepcopy

from .config.const import (
    ADDITIONAL_SCOPES,
    CLAIMS,
    CLIENT_ID,
    CLIENT_SECRET,
    DISCOVERY_URL,
    FEATURES,
    FEATURES_AUTOMATIC_PERSON_CREATION,
    FEATURES_AUTOMATIC_USER_LINKING,
    FEATURES_INCLUDE_GROUPS_SCOPE,
    FEATURES_REQUIRE_EXISTING_USER,
    GROUPS_SCOPE,
    ID_TOKEN_SIGNING_ALGORITHM,
    MAP_GROUPS_TO_ROLES,
    NETWORK,
    REQUIRED_SCOPES,
    ROLES,
)
from .tools.oidc_client import OIDCClient


def create_client(hass, config):
    """Create an immutable client configuration for a new set of logins."""
    scope = REQUIRED_SCOPES
    features = config.get(FEATURES, {})
    if features.get(FEATURES_INCLUDE_GROUPS_SCOPE, True):
        scope += " " + config.get(GROUPS_SCOPE, "groups")
    additional = config.get(ADDITIONAL_SCOPES, [])
    if additional:
        scope += " " + " ".join(additional)
    return OIDCClient(
        hass=hass,
        discovery_url=config[DISCOVERY_URL],
        client_id=config[CLIENT_ID],
        scope=scope,
        client_secret=config.get(CLIENT_SECRET),
        id_token_signing_alg=config.get(ID_TOKEN_SIGNING_ALGORITHM),
        features=features,
        claims=config.get(CLAIMS, {}),
        roles=config.get(ROLES, {}),
        network=config.get(NETWORK, {}),
        map_groups_to_roles=config.get(MAP_GROUPS_TO_ROLES, True),
    )


class LiveOIDC:
    """Swap clients atomically and invalidate unfinished authentication states."""

    def __init__(self, hass, config, provider, states, views):
        self.hass = hass
        self.config = deepcopy(config)
        self.client = views[0].oidc_client
        self.provider = provider
        self.states = states
        self.views = views

    async def async_apply(self, config):
        """Apply changed login settings; established HA sessions are independent."""
        if config == self.config:
            return
        replacement = create_client(self.hass, config)
        previous = self.client
        # No await between invalidating states and replacing view references.
        # Requests already running retain their old client, but cannot finish
        # because their state no longer exists.
        self.states.clear_pending_logins()
        self.provider.update_membership_context(config)
        self.client = replacement
        self.config = deepcopy(config)
        for view in self.views:
            view.oidc_client = replacement
        features = config.get(FEATURES, {})
        self.provider.user_linking = features.get(
            FEATURES_AUTOMATIC_USER_LINKING, False
        )
        self.provider.require_existing_user = features.get(
            FEATURES_REQUIRE_EXISTING_USER, False
        )
        self.provider.create_persons = features.get(
            FEATURES_AUTOMATIC_PERSON_CREATION, True
        )
        await previous.async_close()

    async def async_close(self, _event=None):
        """Close the current client on Home Assistant shutdown."""
        await self.client.async_close()
