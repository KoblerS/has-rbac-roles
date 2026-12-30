"""Config flow for OIDC Authentication integration."""

from __future__ import annotations

import hashlib
import logging
import secrets
from dataclasses import dataclass
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from ..rbac.options import DashboardRBACOptionsFlow, group_selector
from ..tools.oidc_client import (
    OIDCDiscoveryClient,
    OIDCDiscoveryInvalid,
    OIDCJWKSInvalid,
)
from ..tools.validation import (
    sanitize_client_secret,
    validate_client_id,
    validate_discovery_url,
)
from .const import (
    CLAIMS,
    CLIENT_ID,
    CLIENT_SECRET,
    DEFAULT_ADMIN_GROUP,
    DEFAULT_ID_TOKEN_SIGNING_ALGORITHM,
    DISCOVERY_URL,
    DISPLAY_NAME,
    DOMAIN,
    FEATURES,
    FEATURES_INCLUDE_GROUPS_SCOPE,
    MAP_GROUPS_TO_ROLES,
    ROLES,
)
from .provider_catalog import (
    OIDC_PROVIDERS,
    get_provider_docs_url,
    get_provider_name,
)

if TYPE_CHECKING:
    # Home Assistant 2026.9+ aliases voluptuous to probatio at runtime and types its
    # API with probatio. Older versions only have voluptuous, which is used at runtime.
    import probatio as vol
else:
    import voluptuous as vol

_LOGGER = logging.getLogger(__name__)


# Configuration field names
CONF_PROVIDER = "provider"
CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"
CONF_CLIENT_TYPE = "client_type"
CONF_DISCOVERY_URL = "discovery_url"
CONF_ENABLE_GROUPS = "enable_groups"
CONF_ADMIN_GROUP = "admin_group"
CONF_USER_GROUP = "user_group"
CONF_READ_ONLY_GROUP = "read_only_group"


def credentials_schema(current, submitted=None):
    """Always display client type and a masked, never-prefilled secret field."""
    values = submitted or {}
    client_type = values.get(
        CONF_CLIENT_TYPE,
        "confidential" if current.get(CONF_CLIENT_SECRET) else "public",
    )
    return vol.Schema(
        {
            vol.Required(
                CONF_CLIENT_ID,
                default=values.get(CONF_CLIENT_ID, current.get(CONF_CLIENT_ID, "")),
            ): str,
            vol.Required(
                CONF_CLIENT_TYPE, default=client_type
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        {"value": "public", "label": "Public client (PKCE, no secret)"},
                        {
                            "value": "confidential",
                            "label": "Confidential client (client secret required)",
                        },
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(CONF_CLIENT_SECRET, default=""): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
        }
    )


def validate_credentials(current, submitted):
    """Require a secret for confidential clients and preserve it on blank edits."""
    errors = {}
    client_id = submitted[CONF_CLIENT_ID].strip()
    if not validate_client_id(client_id):
        errors[CONF_CLIENT_ID] = "invalid_client_id"
    secret = sanitize_client_secret(submitted.get(CONF_CLIENT_SECRET, ""))
    client_type = submitted.get(
        CONF_CLIENT_TYPE,
        "confidential" if secret or current.get(CONF_CLIENT_SECRET) else "public",
    )
    if client_type == "public":
        secret = ""
    else:
        secret = secret or current.get(CONF_CLIENT_SECRET, "")
        if not secret:
            errors[CONF_CLIENT_SECRET] = "client_secret_required"
    return errors, {CONF_CLIENT_ID: client_id, CONF_CLIENT_SECRET: secret}


def group_names(value):
    """Normalize legacy single values for the UI."""
    return [value] if isinstance(value, str) and value else value or []


CONF_ENABLE_USER_LINKING = "enable_user_linking"
CONF_REQUIRE_EXISTING_USER = "require_existing_user"


@dataclass
class FlowState:
    """State tracking for the configuration flow."""

    provider: str | None = None
    discovery_url: str | None = None


@dataclass
class ClientConfig:
    """Client configuration settings."""

    client_id: str | None = None
    client_secret: str | None = None


@dataclass
class FeatureConfig:
    """Feature configuration settings."""

    enable_groups: bool = False
    admin_group: str | list[str] = DEFAULT_ADMIN_GROUP
    user_group: str | list[str] | None = None
    read_only_group: str | list[str] | None = None
    enable_user_linking: bool = False
    require_existing_user: bool = False


# is_matching is only used for discovered flows, and this integration isn't discovered
# pylint: disable-next=abstract-method
class OIDCConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for OIDC Authentication."""

    VERSION = 1

    def __init__(self):
        """Initialize the config flow."""
        self._flow_state = FlowState()
        self._client_config = ClientConfig()
        self._feature_config = FeatureConfig()

    @property
    def current_provider_config(self) -> dict[str, Any]:
        """Get the configuration for the currently selected provider."""
        if not self._flow_state.provider:
            return {}
        return OIDC_PROVIDERS.get(self._flow_state.provider, {})

    @property
    def current_provider_name(self) -> str:
        """Get the name of the currently selected provider."""
        return get_provider_name(self._flow_state.provider)

    # =================
    # Step 1: Provider selection
    # =================

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step - provider selection."""
        # Check if OIDC is already configured (only one instance allowed)
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        # Check if YAML configuration exists
        if self.hass.data.get(DOMAIN, {}).get("yaml_config"):
            return self.async_abort(reason="yaml_configured")

        errors = {}

        if user_input is not None:
            self._flow_state.provider = user_input[CONF_PROVIDER]

            # If provider has a predefined discovery URL, prefill it but still
            # show the discovery URL step so the user can customize it.
            predefined = self.current_provider_config.get("discovery_url")
            if predefined:
                self._flow_state.discovery_url = predefined

            # Always request discovery URL next (prefilled when available)
            return await self.async_step_discovery_url()

        data_schema = vol.Schema(
            {
                vol.Required(CONF_PROVIDER): vol.In(
                    {key: provider["name"] for key, provider in OIDC_PROVIDERS.items()}
                )
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={},
        )

    # =================
    # Step 2: Discovery URL
    # =================

    async def async_step_discovery_url(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle discovery URL input for providers requiring URL configuration."""
        errors = {}

        if user_input is not None:
            discovery_url = user_input[CONF_DISCOVERY_URL].rstrip("/")

            # Validate discovery URL format
            if not validate_discovery_url(discovery_url):
                errors["discovery_url"] = "invalid_url_format"
            else:
                self._flow_state.discovery_url = discovery_url
                return await self.async_step_validate_connection()

        provider_name = self.current_provider_name
        provider_key = self._flow_state.provider

        # Pre-populate with existing discovery URL if available
        default_url = (
            self._flow_state.discovery_url
            if self._flow_state.discovery_url
            else vol.UNDEFINED
        )

        data_schema = vol.Schema(
            {vol.Required(CONF_DISCOVERY_URL, default=default_url): str}
        )

        return self.async_show_form(
            step_id="discovery_url",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={
                "provider_name": provider_name,
                "documentation_url": get_provider_docs_url(provider_key),
            },
        )

    # =================
    # Step 3: Discovery Validation
    # =================

    async def _handle_validation_actions(
        self, user_input: dict[str, Any]
    ) -> ConfigFlowResult | None:
        """Handle user actions from the validation form so they can fix errors."""
        action = user_input.get("action")

        # Handle special actions first
        if action == "retry":
            return None  # Continue with validation
        if action == "continue":
            return await self.async_step_client_config()

        # Handle redirect actions
        action_handlers = {
            "fix_discovery": self.async_step_discovery_url,
            "change_provider": self.async_step_user,
        }

        handler = action_handlers.get(action) if action else None
        return await handler() if handler else None

    async def _perform_oidc_validation(self) -> tuple[dict, dict]:
        """Perform the actual OIDC validation and return discovery doc and errors."""
        errors = {}
        discovery_doc = {}

        try:
            discovery_client = OIDCDiscoveryClient(
                discovery_url=self._flow_state.discovery_url or "",
                http_session=async_get_clientsession(self.hass),
                verification_context={
                    # Cannot be changed from the UI config currently
                    "id_token_signing_alg": DEFAULT_ID_TOKEN_SIGNING_ALGORITHM,
                },
            )

            discovery_doc = await discovery_client.fetch_discovery_document()
            await discovery_client.fetch_jwks(discovery_doc["jwks_uri"])

        except OIDCDiscoveryInvalid as e:
            errors["base"] = "discovery_invalid"
            errors["detail_string"] = e.get_detail_string()
        except OIDCJWKSInvalid:
            errors["base"] = "jwks_invalid"
        except aiohttp.ClientError:
            errors["base"] = "cannot_connect"
        # pylint: disable-next=broad-except
        except Exception:
            _LOGGER.exception("Unexpected error during validation")
            errors["base"] = "unknown"

        return discovery_doc, errors

    def _get_action_options(self, has_errors: bool) -> dict[str, str]:
        """Get action options based on validation state."""
        if has_errors:
            return {
                "retry": "Retry Validation",
                "fix_discovery": "Change Discovery URL",
                "change_provider": "Change Provider",
            }
        return {
            "continue": "Continue Setup",
            "fix_discovery": "Change Discovery URL",
            "change_provider": "Change Provider",
        }

    def _build_discovery_success_details(self, discovery_doc: dict) -> str:
        """Build success details from discovery document."""
        return (
            f"✅ Connected and verified succesfully!\n"
            f"_Discovered valid OIDC issuer: {discovery_doc['issuer']}_\n\n"
        )

    def _build_error_details(self, errors: dict[str, str]) -> str:
        """Build error details from validation errors."""

        base = errors.get("base", "")
        detail_string = errors.get("detail_string", "")

        error_messages = {
            "discovery_invalid": (
                "❌ **Discovery document could not be validated.**\n"
                "Please verify the discovery URL is correct and accessible.\n\n"
                f"_({detail_string})_"
            ),
            "jwks_invalid": (
                "❌ **JWKS validation failed**\n"
                "The JSON Web Key Set could not be retrieved or validated."
            ),
            "cannot_connect": (
                "❌ **Connection failed**\n"
                "Unable to connect to the OIDC provider. Check your network and URL."
            ),
        }
        return error_messages.get(base, "")

    async def _build_validation_form(
        self, errors: dict[str, str], discovery_doc: dict | None = None
    ) -> ConfigFlowResult:
        """Build the validation form with errors and action options."""
        action_options = self._get_action_options(bool(errors))
        data_schema = vol.Schema({vol.Required("action"): vol.In(action_options)})

        # Build description with discovery details
        description_placeholders = {
            "discovery_url": self._flow_state.discovery_url,
            "provider_name": self.current_provider_name,
            "discovery_details": "",
            "documentation_url": get_provider_docs_url(self._flow_state.provider),
        }

        # Add appropriate details based on validation state
        if discovery_doc and not errors:
            description_placeholders["discovery_details"] = (
                self._build_discovery_success_details(discovery_doc)
            )
        elif errors:
            description_placeholders["discovery_details"] = self._build_error_details(
                errors
            )

        return self.async_show_form(
            step_id="validate_connection",
            data_schema=data_schema,
            errors=errors,
            description_placeholders=description_placeholders,
        )

    async def async_step_validate_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Validate the OIDC configuration by testing discovery and JWKS."""
        # Handle user actions from validation form
        if user_input is not None:
            action_result = await self._handle_validation_actions(user_input)
            if action_result is not None:
                return action_result

        # Perform validation (either initial attempt or retry)
        discovery_doc, errors = await self._perform_oidc_validation()

        # Always show validation form with results (success or error)
        return await self._build_validation_form(errors, discovery_doc)

    # =================
    # Step 4: Configure client details (client_id & client_secret)
    # =================

    async def _proceed_to_next_step_after_client_config(self) -> ConfigFlowResult:
        """Proceed to next step after client config."""
        if self.current_provider_config.get("supports_groups", True):
            return await self.async_step_groups_config()
        return await self.async_step_user_linking()

    async def async_step_client_config(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle client ID and client type selection."""
        errors = {}

        current = {CONF_CLIENT_ID: self._client_config.client_id or ""}
        if user_input is not None:
            errors, data = validate_credentials(current, user_input)
            if not errors:
                self._client_config.client_id = data[CONF_CLIENT_ID]
                self._client_config.client_secret = data[CONF_CLIENT_SECRET] or None
                return await self._proceed_to_next_step_after_client_config()
        provider_name = self.current_provider_name
        data_schema = credentials_schema(current, user_input)

        return self.async_show_form(
            step_id="client_config",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={
                "provider_name": provider_name,
                "discovery_url": self._flow_state.discovery_url or "",
                "documentation_url": get_provider_docs_url(self._flow_state.provider),
            },
        )

    # =================
    # Step 5: Configure groups settings
    # =================

    async def async_step_groups_config(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure groups and roles."""
        errors = {}

        if user_input is not None:
            self._feature_config.enable_groups = user_input.get(
                CONF_ENABLE_GROUPS, False
            )
            if self._feature_config.enable_groups:
                self._feature_config.admin_group = user_input.get(
                    CONF_ADMIN_GROUP, "admins"
                )
                self._feature_config.user_group = user_input.get(CONF_USER_GROUP)

            self._feature_config.read_only_group = user_input.get(CONF_READ_ONLY_GROUP)
            return await self.async_step_user_linking()

        default_admin_group = self.current_provider_config.get(
            "default_admin_group", "admins"
        )

        data_schema_dict: dict[Any, Any] = {
            vol.Optional(CONF_ENABLE_GROUPS, default=True): bool
        }

        # Add group configuration fields if groups are enabled
        if user_input is None or user_input.get(CONF_ENABLE_GROUPS, True):
            data_schema_dict.update(
                {
                    vol.Optional(
                        CONF_ADMIN_GROUP, default=group_names(default_admin_group)
                    ): group_selector(),
                    vol.Optional(CONF_USER_GROUP): group_selector(),
                    vol.Optional(CONF_READ_ONLY_GROUP): group_selector(),
                }
            )

        data_schema = vol.Schema(data_schema_dict)

        return self.async_show_form(
            step_id="groups_config",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={"provider_name": self.current_provider_name},
        )

    # =================
    # Step 6: Configure user linking
    # =================

    async def async_step_user_linking(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure user linking options."""
        errors = {}

        if user_input is not None:
            self._feature_config.enable_user_linking = user_input.get(
                CONF_ENABLE_USER_LINKING, False
            )
            self._feature_config.require_existing_user = user_input.get(
                CONF_REQUIRE_EXISTING_USER, False
            )
            return await self.async_step_finalize()

        data_schema = vol.Schema(
            {
                vol.Optional(CONF_ENABLE_USER_LINKING, default=False): bool,
                vol.Optional(CONF_REQUIRE_EXISTING_USER, default=False): bool,
            }
        )

        return self.async_show_form(
            step_id="user_linking",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={},
        )

    # =================
    # Step 7: Finalize and create entry
    # =================

    async def async_step_finalize(self) -> ConfigFlowResult:
        """Finalize the configuration and create the config entry."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        # Build the configuration
        config_data = {
            "provider": self._flow_state.provider,
            "client_id": self._client_config.client_id,
            "discovery_url": self._flow_state.discovery_url,
            "display_name": f"{self.current_provider_name}",
        }

        # Add optional fields
        if self._client_config.client_secret:
            config_data["client_secret"] = self._client_config.client_secret

        # Configure features
        features = {
            "automatic_user_linking": self._feature_config.enable_user_linking,
            "require_existing_user": self._feature_config.require_existing_user,
            "automatic_person_creation": True,
            "include_groups_scope": self._feature_config.enable_groups,
        }
        config_data["features"] = features

        # Configure claims using provider defaults
        claims = self.current_provider_config["claims"].copy()
        config_data["claims"] = claims

        # Configure roles if groups are enabled
        if self._feature_config.enable_groups:
            roles = {}
            roles["admin"] = self._feature_config.admin_group or []
            if self._feature_config.user_group:
                roles["user"] = self._feature_config.user_group
            if self._feature_config.read_only_group:
                roles["read_only"] = self._feature_config.read_only_group
            config_data["roles"] = roles

        title = f"{self.current_provider_name}"

        return self.async_create_entry(title=title, data=config_data)

    # =================
    # Allow reconfiguration of client ID and secret
    # =================

    async def _validate_reconfigure_input(
        self, entry, user_input: dict[str, Any]
    ) -> tuple[dict[str, str], dict[str, Any] | None]:
        """Validate reconfigure input and return errors and data updates."""
        errors, updates = validate_credentials(entry.data, user_input)
        return errors, updates if not errors else None

    def _build_reconfigure_schema(self, current_data, user_input):
        """Display client type and credentials without exposing the stored secret."""
        return credentials_schema(current_data, user_input)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of OIDC client credentials."""
        errors = {}
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            try:
                errors, data_updates = await self._validate_reconfigure_input(
                    entry, user_input
                )

                # The update listener swaps the running client without reloading HA.
                if not errors:
                    return self.async_update_and_abort(
                        entry,
                        data_updates=data_updates or {},
                        reason="reconfigure_applied",
                    )
            # pylint: disable-next=broad-except
            except Exception:
                _LOGGER.exception("Unexpected error during reconfiguration")
                errors["base"] = "unknown"

        # Show form
        current_data = entry.data
        data_schema = self._build_reconfigure_schema(current_data, user_input)

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=data_schema,
            errors=errors,
            description_placeholders={
                "provider_name": get_provider_name(current_data.get("provider")),
                "discovery_url": current_data.get("discovery_url", ""),
            },
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return IntegratedOptionsFlow(config_entry)


class OIDCOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow for OIDC Authentication."""

    async def async_step_init(self, user_input=None):
        """Handle options flow."""
        if user_input is not None:
            # Process the updated configuration
            updated_features = {
                "automatic_user_linking": user_input.get("enable_user_linking", False),
                "require_existing_user": user_input.get("require_existing_user", False),
                "include_groups_scope": user_input.get("enable_groups", False),
            }

            updated_roles = {}
            if user_input.get("enable_groups", False):
                updated_roles["admin"] = user_input.get("admin_group", [])
                if user_input.get("user_group"):
                    updated_roles["user"] = user_input["user_group"]
                if user_input.get("read_only_group"):
                    updated_roles["read_only"] = user_input["read_only_group"]

            # Update the config entry data
            new_data = self.config_entry.data.copy()
            new_data["features"] = {**new_data.get("features", {}), **updated_features}
            if user_input.get("enable_groups", False):
                new_data["roles"] = updated_roles
            elif "roles" in new_data and not user_input.get("enable_groups", False):
                # Remove roles if groups are disabled
                del new_data["roles"]

            # Update the config entry
            self.hass.config_entries.async_update_entry(
                self.config_entry, data=new_data
            )

            return self.async_create_entry(title="", data={})

        current_config = self.config_entry.data
        current_features = current_config.get("features", {})
        current_roles = current_config.get("roles", {})

        # Determine if this provider supports groups
        provider = current_config.get("provider", "authentik")
        provider_supports_groups = OIDC_PROVIDERS.get(provider, {}).get(
            "supports_groups", True
        )

        # Build schema based on provider capabilities
        schema_dict: dict[Any, Any] = {
            vol.Optional(
                "enable_user_linking",
                default=current_features.get("automatic_user_linking", False),
            ): bool,
            vol.Optional(
                "require_existing_user",
                default=current_features.get("require_existing_user", False),
            ): bool,
        }

        # Add groups options if provider supports them
        if provider_supports_groups:
            enable_groups_default = current_features.get("include_groups_scope", False)
            schema_dict[
                vol.Optional("enable_groups", default=enable_groups_default)
            ] = bool

            # Add group name fields if groups are currently enabled or being enabled
            if enable_groups_default or (
                user_input and user_input.get("enable_groups", False)
            ):
                schema_dict.update(
                    {
                        vol.Optional(
                            "admin_group",
                            default=group_names(
                                current_roles.get("admin", DEFAULT_ADMIN_GROUP)
                            ),
                        ): group_selector(),
                        vol.Optional(
                            "user_group",
                            default=group_names(current_roles.get("user", [])),
                        ): group_selector(),
                        vol.Optional(
                            "read_only_group",
                            default=group_names(current_roles.get("read_only", [])),
                        ): group_selector(),
                    }
                )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(schema_dict),
            description_placeholders={
                "provider_name": get_provider_name(provider),
            },
        )


class IntegratedOptionsFlow(DashboardRBACOptionsFlow, OIDCOptionsFlowHandler):
    """Single configuration menu for authentication and dashboard roles."""

    def __init__(self, entry):

        self._entry = entry
        self._auth_step = False
        DashboardRBACOptionsFlow.__init__(
            self,
            SimpleNamespace(
                options=dict(entry.options.get("rbac", {})),
                data={"enabled": False, "roles": {}, "users": {}, "oidc_groups": {}},
            ),
        )

    async def async_step_init(self, user_input=None):
        del user_input
        options = [
            "credentials",
            "authentication",
            "scim",
            "access_control",
            "add_role",
        ]
        if self._settings["roles"]:
            options.extend(["edit_role", "delete_role"])
        return self.async_show_menu(step_id="init", menu_options=options)

    async def async_step_scim(self, user_input=None):
        """Configure provisioning and issue a token that is shown only once."""
        self._auth_step = True
        current = dict(self._entry.options.get("scim", {}))
        if user_input is not None:
            current.update(
                {
                    "enabled": user_input["enabled"],
                    "default_scope": user_input["default_scope"],
                }
            )
            token = None
            if current["enabled"] and (
                user_input.get("rotate_token") or not current.get("token_hash")
            ):
                token = secrets.token_urlsafe(32)
                current["token_hash"] = hashlib.sha256(token.encode()).hexdigest()
            self.hass.config_entries.async_update_entry(
                self._entry, options={**self._entry.options, "scim": current}
            )
            if token:
                return self.async_show_form(
                    step_id="scim_token",
                    data_schema=vol.Schema({}),
                    description_placeholders={
                        "token": token,
                        "endpoint": "/auth/oidc/scim/v2",
                    },
                )
            return self.async_create_entry(title="", data={})
        return self.async_show_form(
            step_id="scim",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "enabled", default=current.get("enabled", False)
                    ): bool,
                    vol.Required(
                        "default_scope",
                        default=current.get("default_scope", "read_only"),
                    ): vol.In({"read_only": "Read only", "user": "User"}),
                    vol.Optional("rotate_token", default=False): bool,
                }
            ),
        )

    async def async_step_scim_token(self, user_input=None):
        """Finish without storing the raw token in entry data."""
        del user_input
        return self.async_create_entry(title="", data={})

    async def async_step_credentials(self, user_input=None):
        """Update client credentials while retaining dashboard assignments."""
        self._auth_step = True
        errors = {}
        if user_input is not None:
            errors, updates = validate_credentials(self._entry.data, user_input)
            if not errors:
                self.hass.config_entries.async_update_entry(
                    self._entry, data={**self._entry.data, **updates}
                )
                return self.async_create_entry(title="", data={})
        return self.async_show_form(
            step_id="credentials",
            errors=errors,
            data_schema=credentials_schema(self._entry.data, user_input),
        )

    async def async_step_authentication(self, user_input=None):
        """Edit authentication settings while preserving dashboard options."""
        self._auth_step = True
        result = await OIDCOptionsFlowHandler.async_step_init(self, user_input)
        if result.get("type") == "form":
            result["step_id"] = "authentication"
        return result

    def async_create_entry(
        self, *, title="", data, description=None, description_placeholders=None
    ):
        """Save only the settings edited by the selected menu step."""
        options = dict(self._entry.options)
        if not self._auth_step:
            options["rbac"] = data
        return super().async_create_entry(
            title=title,
            data=options,
            description=description,
            description_placeholders=description_placeholders,
        )


def convert_ui_config_entry_to_internal_format(config_data: dict) -> dict:
    """Convert config entry data to internal configuration format."""
    my_config = {}

    # Required fields
    my_config[CLIENT_ID] = config_data["client_id"]
    my_config[DISCOVERY_URL] = config_data["discovery_url"]

    # Optional fields
    if config_data.get("client_secret"):
        my_config[CLIENT_SECRET] = config_data["client_secret"]

    if "display_name" in config_data:
        my_config[DISPLAY_NAME] = config_data["display_name"]

    # Features configuration
    if "features" in config_data:
        my_config[FEATURES] = config_data["features"]

    # Claims configuration
    if "claims" in config_data:
        my_config[CLAIMS] = config_data["claims"]

    # Roles configuration
    if "roles" in config_data:
        my_config[ROLES] = config_data["roles"]

    # With groups off, the groups claim must not grant a role (such as the
    # default "admins" group), even if the identity provider sends it
    features = config_data.get("features", {})
    my_config[MAP_GROUPS_TO_ROLES] = features.get(FEATURES_INCLUDE_GROUPS_SCOPE, True)

    if "roles" in my_config and not my_config["roles"].get("user"):
        my_config["roles"].pop("user", None)
    return my_config
