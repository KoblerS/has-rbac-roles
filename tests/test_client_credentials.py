"""Client secrets are explicit, validated, masked and editable."""

from homeassistant.data_entry_flow import FlowResultType

from custom_components.auth_oidc.config.ui_flow import (
    convert_ui_config_entry_to_internal_format,
    credentials_schema,
    validate_credentials,
)

from .mocks.oidc_server import mock_oidc_responses
from .test_hass_ui_config_flow import async_add_entry


def test_confidential_requires_secret_and_blank_edit_preserves_it():
    submitted = {
        "client_id": "client",
        "client_type": "confidential",
        "client_secret": "",
    }
    errors, _ = validate_credentials({}, submitted)
    assert errors == {"client_secret": "client_secret_required"}
    errors, data = validate_credentials({"client_secret": "existing"}, submitted)
    assert errors == {}
    assert data["client_secret"] == "existing"


def test_public_removes_secret_from_runtime_configuration():
    errors, data = validate_credentials(
        {"client_secret": "old"},
        {
            "client_id": "client",
            "client_type": "public",
            "client_secret": "ignored",
        },
    )
    assert errors == {}
    config = convert_ui_config_entry_to_internal_format(
        {**data, "discovery_url": "https://issuer/discovery"}
    )
    assert "client_secret" not in config


def test_schema_never_prefills_saved_or_submitted_secret():
    schema = credentials_schema(
        {"client_secret": "saved"}, {"client_secret": "submitted"}
    )
    key = next(key for key in schema.schema if str(key) == "client_secret")
    assert key.default() == ""
    assert schema.schema[key].config["type"] == "password"


async def test_credentials_menu_preserves_rbac_and_supports_switching_to_public(hass):
    with mock_oidc_responses():
        entry = await async_add_entry(hass)
    rbac = dict(entry.options["rbac"])
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert "credentials" in result["menu_options"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "credentials"}
    )
    assert result["step_id"] == "credentials"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "client_id": "new-client",
            "client_type": "public",
            "client_secret": "",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data["client_secret"] == ""
    assert entry.options["rbac"] == rbac
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "credentials"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "client_id": "new-client",
            "client_type": "confidential",
            "client_secret": "",
        },
    )
    assert result["errors"] == {"client_secret": "client_secret_required"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "client_id": "new-client",
            "client_type": "confidential",
            "client_secret": "new-secret",
        },
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert entry.data["client_secret"] == "new-secret"
    assert entry.options["rbac"] == rbac
