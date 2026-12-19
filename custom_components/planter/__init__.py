"""Home Assistant integration for monitoring planters."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import CONF_MOISTURE_SENSOR, DOMAIN, PLATFORMS, RUNTIME_DATA
from .coordinator import PlanterRuntime


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the integration."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a configured planter."""
    sensor_id = entry.data.get(CONF_MOISTURE_SENSOR)
    device_id = entry.data.get("device_id")
    sensor = er.async_get(hass).async_get(sensor_id) if sensor_id else None
    device = dr.async_get(hass).async_get(device_id) if device_id else None
    if (
        sensor is None
        or sensor.domain != "sensor"
        or sensor.device_id != device_id
        or device is None
    ):
        raise ConfigEntryNotReady(
            "The selected moisture sensor or its associated device no longer exists"
        )
    try:
        runtime = PlanterRuntime(hass, entry)
    except ValueError as err:
        raise ConfigEntryNotReady(str(err)) from err
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {RUNTIME_DATA: runtime}
    await runtime.async_setup()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a configured planter."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    runtime: PlanterRuntime = hass.data[DOMAIN][entry.entry_id][RUNTIME_DATA]
    await runtime.async_unload()
    hass.data[DOMAIN].pop(entry.entry_id)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: ConfigEntry
) -> None:
    """Reload after config entry changes."""
    await hass.config_entries.async_reload(entry.entry_id)
