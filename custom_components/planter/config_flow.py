"""Config flow for Planter."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    DeviceSelector,
    EntitySelector,
    EntitySelectorConfig,
)

from .const import CONF_MOISTURE_SENSOR, DOMAIN


class PlanterConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure a planter using an existing moisture sensor device."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Select a device containing a supported moisture sensor."""
        errors: dict[str, str] = {}
        if user_input is not None:
            device_id = user_input["device_id"]
            sensors = self._device_moisture_sensors(device_id)
            if not sensors:
                errors["base"] = "invalid_device"
            else:
                self._device_id = device_id
                self._sensor_ids = sensors
                if len(sensors) == 1:
                    return await self._async_create_entry(sensors[0])
                return self._show_sensor_selector()

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("device_id"): DeviceSelector(
                        {
                            "entity": {
                                "domain": "sensor",
                                "device_class": SensorDeviceClass.MOISTURE,
                            }
                        }
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_select_sensor(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Select a moisture entity when the device has several."""
        if user_input is not None:
            sensor_id = user_input[CONF_MOISTURE_SENSOR]
            if sensor_id not in self._sensor_ids:
                return self.async_abort(reason="invalid_sensor")
            return await self._async_create_entry(sensor_id)
        return self._show_sensor_selector()

    def _show_sensor_selector(self) -> config_entries.ConfigFlowResult:
        """Show only eligible moisture sensors belonging to the selected device."""
        return self.async_show_form(
            step_id="select_sensor",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MOISTURE_SENSOR): EntitySelector(
                        EntitySelectorConfig(
                            domain="sensor",
                            device_class=SensorDeviceClass.MOISTURE,
                            include_entities=self._sensor_ids,
                        )
                    )
                }
            ),
        )

    def _device_moisture_sensors(self, device_id: str) -> list[str]:
        """Find percentage moisture entities attached to a registered device."""
        if dr.async_get(self.hass).async_get(device_id) is None:
            return []
        entity_registry = er.async_get(self.hass)
        candidates: list[str] = []
        for entity in er.async_entries_for_device(entity_registry, device_id):
            if entity.domain != "sensor":
                continue
            state = self.hass.states.get(entity.entity_id)
            device_class = (
                entity.device_class
                or entity.original_device_class
                or (state.attributes.get("device_class") if state else None)
            )
            if device_class != SensorDeviceClass.MOISTURE:
                continue
            unit = state.attributes.get("unit_of_measurement") if state else None
            if unit not in (None, "%"):
                continue
            candidates.append(entity.entity_id)
        return candidates

    async def _async_create_entry(
        self, sensor_id: str
    ) -> config_entries.ConfigFlowResult:
        """Create a unique config entry for the selected sensor."""
        await self.async_set_unique_id(sensor_id)
        self._abort_if_unique_id_configured()
        state = self.hass.states.get(sensor_id)
        return self.async_create_entry(
            title=(
                state.attributes.get("friendly_name", sensor_id)
                if state
                else sensor_id
            ),
            data={
                CONF_MOISTURE_SENSOR: sensor_id,
                "device_id": self._device_id,
            },
        )
