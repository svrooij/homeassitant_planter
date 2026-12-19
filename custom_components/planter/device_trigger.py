"""Device triggers for Planter moisture alerts."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import event
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_DOMAIN,
    CONF_ENTITY_ID,
    CONF_PLATFORM,
    CONF_TYPE,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import (
    CONF_MOISTURE_SENSOR,
    DOMAIN,
    EVENT_NEEDS_WATER,
    EVENT_TOO_MUCH_WATER,
)

TRIGGER_EVENTS = {
    "needs_water": EVENT_NEEDS_WATER,
    "too_much_water_given": EVENT_TOO_MUCH_WATER,
}

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_TYPE): vol.In(TRIGGER_EVENTS),
        vol.Required(CONF_ENTITY_ID): cv.entity_id,
    }
)


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, str]]:
    """Expose moisture alert triggers for each configured sensor on the device."""
    triggers = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.data.get("device_id") != device_id:
            continue
        sensor_id = entry.data.get(CONF_MOISTURE_SENSOR)
        if not sensor_id:
            continue
        triggers.extend(
            {
                CONF_PLATFORM: "device",
                CONF_DOMAIN: DOMAIN,
                CONF_DEVICE_ID: device_id,
                CONF_ENTITY_ID: sensor_id,
                CONF_TYPE: trigger_type,
            }
            for trigger_type in TRIGGER_EVENTS
        )
    return triggers


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    """Attach an automation device trigger to the corresponding event."""
    config = TRIGGER_SCHEMA(config)
    event_config = event.TRIGGER_SCHEMA(
        {
            event.CONF_PLATFORM: "event",
            event.CONF_EVENT_TYPE: TRIGGER_EVENTS[config[CONF_TYPE]],
            event.CONF_EVENT_DATA: {
                CONF_DEVICE_ID: config[CONF_DEVICE_ID],
                CONF_ENTITY_ID: config[CONF_ENTITY_ID],
            },
        }
    )
    return await event.async_attach_trigger(
        hass, event_config, action, trigger_info, platform_type="device"
    )
