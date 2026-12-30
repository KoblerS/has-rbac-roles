"""Fixtures for testing."""

import pytest


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


# pytest-homeassistant's Linux Bluetooth patch target is absent on macOS.
# These authentication tests do not use Bluetooth adapters.
import sys

if sys.platform == "darwin":

    @pytest.fixture(scope="session", autouse=True)
    def mock_bluetooth_adapters():
        yield


@pytest.fixture(autouse=True)
def completed_onboarding():
    """Auth scenarios run on an already configured HA installation."""
    from unittest.mock import patch

    with patch(
        "homeassistant.components.onboarding.async_is_user_onboarded", return_value=True
    ):
        yield


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    """Keep auth deadlines deterministic when the host clock jumps during tests."""
    for item in items:
        if item.get_closest_marker("freeze_time") is None:
            item.add_marker(
                pytest.mark.freeze_time(real_asyncio=True, ignore=["asyncio"])
            )
