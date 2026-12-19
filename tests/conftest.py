"""Shared fixtures for Planter integration tests."""

import pytest

pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture(autouse=True)
def enable_custom_components(enable_custom_integrations):
    """Load the Planter integration from the repository."""
    return enable_custom_integrations
