"""OIDC Integration for Home Assistant."""

import logging
from collections import OrderedDict

from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_CLOSE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError

# Import and re-export config schema explicitly for HA
from .config import (
    CONFIG_SCHEMA as CONFIG_SCHEMA,
)

# Get all the constants for the config
from .config import (
    DOMAIN,
    FEATURES,
    FEATURES_DEFAULT_REDIRECT,
    FEATURES_FORCE_HTTPS,
    STATIC_FILE_REGISTRATIONS,
    convert_ui_config_entry_to_internal_format,
)
from .endpoints import (
    OIDCCallbackView,
    OIDCDeviceConfirmView,
    OIDCDeviceSSE,
    OIDCDeviceView,
    OIDCFinishView,
    OIDCRedirectView,
    OIDCWelcomeView,
)
from .endpoints.auth_providers import take_over_auth_providers
from .endpoints.authorize import take_over_authorize_page
from .profile import async_setup_profile
from .provider import OpenIDAuthProvider, has_login_hook
from .rbac import async_setup_rbac
from .runtime import LiveOIDC, create_client
from .scim import async_setup_scim
from .stores.rate_limit import WrongCodeRateLimit
from .stores.state_store import StateStore
from .tools.types import OIDCWelcomeOptions

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config):
    """Add the OIDC Auth Provider to the providers in Home Assistant (YAML config)."""
    if DOMAIN not in config:
        return True

    my_config = config[DOMAIN]

    # Store YAML config for later access by config flow
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = {}
    hass.data[DOMAIN]["yaml_config"] = my_config

    await _setup_oidc_provider(hass, my_config)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Set up OIDC Authentication from a config entry (UI config)."""
    # A second setup would register the routes and listeners again
    if hass.data.get(DOMAIN, {}).get("yaml_config"):
        raise ConfigEntryError(
            "OIDC is already configured in YAML. "
            + "Remove either the YAML configuration or this entry."
        )

    # Convert config entry data to the format expected by the existing setup
    config_data = entry.data.copy()

    # Convert config entry format to internal format
    my_config = convert_ui_config_entry_to_internal_format(config_data)

    await async_setup_profile(hass)
    await async_setup_scim(hass, entry)
    await async_setup_rbac(hass, entry)
    await _setup_oidc_provider(hass, my_config)
    return True


async def async_unload_entry(_hass: HomeAssistant, _entry: ConfigEntry):
    """Unload a config entry."""
    # OIDC auth providers cannot be easily unloaded as they are integrated
    # into Home Assistant's auth system. A restart is required.
    return False


async def _register_oidc_provider(
    hass: HomeAssistant, my_config: dict, state_store: StateStore
):
    """Register the OIDC provider in Home Assistant's auth system."""
    # Use private APIs until there is a real auth platform
    # pylint: disable=protected-access

    providers = OrderedDict()
    provider = OpenIDAuthProvider(hass, hass.auth._store, my_config, state_store)
    await provider.async_initialize()

    existing_auth_providers = hass.auth._providers.copy()
    _LOGGER.debug("Current auth providers: %s", list(existing_auth_providers.keys()))
    auth_provider_count = len(existing_auth_providers)
    has_trusted_networks_provider_first = False

    if auth_provider_count > 0:
        # Pop the first provider from the existing providers to check if it's trusted_networks
        first_provider_key, first_provider_obj = next(
            iter(existing_auth_providers.items())
        )
        existing_auth_providers.pop(first_provider_key)

        if first_provider_key[0] == "trusted_networks":
            _LOGGER.info(
                "Trusted Networks provider detected as the first auth provider. "
                + "Keeping registration order intact."
            )
            providers[first_provider_key] = first_provider_obj
            has_trusted_networks_provider_first = True
        else:
            # Reset back to what we had before
            existing_auth_providers = hass.auth._providers.copy()

    # Register OIDC at the start of the array
    # OIDC needs to be first because it needs to process the login cookie after sign-in
    providers[(provider.type, provider.id)] = provider

    # Add back any other providers that were already registered
    providers.update(existing_auth_providers)

    _LOGGER.debug("Final auth providers: %s", list(providers.values()))
    hass.auth._providers = providers
    # pylint: enable=protected-access

    manager = hass.data.get("auth_oidc_scope_manager")
    if manager is not None:
        await manager.async_reconcile()
    _LOGGER.info("Registered OIDC provider")
    return provider, has_trusted_networks_provider_first


async def _setup_oidc_provider(hass: HomeAssistant, my_config: dict):
    """Set up the OIDC provider with the given configuration."""
    # pylint: disable=too-many-locals
    state_store = StateStore(hass)
    await state_store.async_remove_legacy_storage()

    provider, has_trusted_networks_provider_first = await _register_oidc_provider(
        hass, my_config, state_store
    )

    features_config = my_config.get(FEATURES, {})
    oidc_client = create_client(hass, my_config)

    # Register the views
    force_https = features_config.get(FEATURES_FORCE_HTTPS, False)
    default_redirect = features_config.get(FEATURES_DEFAULT_REDIRECT, False)

    # Register the static paths
    for url_path, (file_path, cache_headers) in STATIC_FILE_REGISTRATIONS.items():
        await hass.http.async_register_static_paths(
            [StaticPathConfig(url_path, file_path, cache_headers)]
        )

    hass.http.register_view(
        OIDCWelcomeView(
            provider,
            state_store,
            OIDCWelcomeOptions(
                force_https=force_https,
                prefers_skipping=default_redirect,
            ),
        )
    )
    hass.http.register_view(OIDCDeviceSSE(state_store))
    redirect_view = OIDCRedirectView(oidc_client, state_store, force_https)
    callback_view = OIDCCallbackView(oidc_client, provider, state_store, force_https)
    hass.http.register_view(redirect_view)
    hass.http.register_view(callback_view)
    runtime = LiveOIDC(
        hass,
        my_config,
        provider,
        state_store,
        [redirect_view, callback_view],
    )
    hass.data["auth_oidc_runtime"] = runtime
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_CLOSE, runtime.async_close)
    hass.http.register_view(OIDCFinishView(state_store))
    hass.http.register_view(
        OIDCDeviceView(state_store, WrongCodeRateLimit(), force_https)
    )
    hass.http.register_view(
        OIDCDeviceConfirmView(state_store, provider.name, force_https)
    )

    await async_setup_profile(hass)
    _LOGGER.info("Registered OIDC views")

    take_over_authorize_page(
        hass, provider, force_https, has_trusted_networks_provider_first
    )

    # Newer Home Assistant versions ask the provider itself if it can be offered
    if not has_login_hook():
        take_over_auth_providers(hass, provider)

    return True
