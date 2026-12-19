"""Shared entity helpers for Planter."""

from homeassistant.helpers.entity import DeviceInfo, Entity

from .coordinator import PlanterRuntime


class PlanterEntity(Entity):
    """Base class for entities associated with the selected sensor device."""

    _attr_has_entity_name = True

    def __init__(self, runtime: PlanterRuntime) -> None:
        """Initialize the entity."""
        self.runtime = runtime
        self._attr_device_info: DeviceInfo = runtime.device_info

    async def async_added_to_hass(self) -> None:
        """Subscribe to updates from the shared runtime."""
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.add_listener(self.async_write_ha_state))
