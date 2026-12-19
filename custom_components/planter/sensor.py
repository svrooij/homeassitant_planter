"""Sensor entities for Planter."""

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .const import DOMAIN
from .coordinator import PlanterRuntime
from .entity import PlanterEntity


async def async_setup_entry(hass, entry, async_add_entities) -> None:
    """Set up the last-watered sensor."""
    runtime: PlanterRuntime = hass.data[DOMAIN][entry.entry_id]["runtime"]
    async_add_entities([LastWateredSensor(runtime, entry.entry_id)])


class LastWateredSensor(PlanterEntity, SensorEntity):
    """Timestamp of the most recently inferred watering."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_name = "Last watering"

    def __init__(self, runtime: PlanterRuntime, entry_id: str) -> None:
        """Initialize the sensor."""
        super().__init__(runtime)
        self._attr_unique_id = f"{entry_id}_last_watering"

    @property
    def native_value(self):
        """Return the last inferred watering time."""
        return self.runtime.last_watered
